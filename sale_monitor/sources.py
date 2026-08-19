"""Fetch and parse external sale sources."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod
from typing import Any

import requests
from bs4 import BeautifulSoup

from .store import StateStore
from .util import Alert, USER_AGENT, find_snippets, normalize, relevant_snippets, sale_fingerprint, sha256


class Source(ABC):
    name: str

    @abstractmethod
    def check(self, config: dict, store: StateStore) -> list[Alert]:
        ...

    @abstractmethod
    def record_baseline(self, config: dict, store: StateStore) -> None:
        """Fetch current state without generating alerts."""
        ...


class HttpSource(Source):
    url: str
    state_key: str

    def fetch(self, url: str) -> str:
        resp = requests.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "ja,en;q=0.9"},
            timeout=45,
        )
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text


class AnaTimesaleSource(HttpSource):
    name = "ANA Time Sale"
    state_key = "ana_timesale"

    def _fetch_bundle(self, cfg: dict) -> str:
        html = self.fetch(cfg["url"])
        parts = [html]
        scripts = sorted(
            set(
                re.findall(
                    r"/international/theme/special_prj/js/[^\"']+\.js", html
                )
            )
        )
        for script in scripts:
            js_url = "https://www.ana.co.jp" + script
            try:
                parts.append(self.fetch(js_url))
            except requests.RequestException:
                continue
        return "\n".join(parts)

    def _fingerprint(self, blob: str) -> str:
        html, _, rest = blob.partition("\n")
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = normalize(soup.get_text("\n", strip=True))
        return sale_fingerprint(text + "\n" + rest)

    def record_baseline(self, config: dict, store: StateStore) -> None:
        cfg = config["monitors"]["ana_timesale"]
        if not cfg.get("enabled", True):
            return
        store.set_hash(self.state_key, sha256(self._fingerprint(self._fetch_bundle(cfg))))

    def check(self, config: dict, store: StateStore) -> list[Alert]:
        cfg = config["monitors"]["ana_timesale"]
        if not cfg.get("enabled", True):
            return []

        blob = self._fetch_bundle(cfg)
        digest = sha256(self._fingerprint(blob))
        if not store.hash_changed(self.state_key, digest):
            return []

        html = blob.split("\n", 1)[0]
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = normalize(soup.get_text(" ", strip=True))
        snippets = relevant_snippets(text + " " + blob, config)

        return [
            Alert(
                source=self.name,
                title="ANA 国际线 Time Sale 页面有更新",
                message=(
                    "检测到 ANA タイムセール 页面或关联脚本内容变化。"
                    "请打开链接确认悉尼/珀斯/墨尔本方向是否促销。"
                ),
                url=cfg["url"],
                snippets=snippets,
            )
        ]


class AnaHelloBlueSource(HttpSource):
    name = "ANA Hello Blue"
    state_key = "ana_hello_blue"

    def record_baseline(self, config: dict, store: StateStore) -> None:
        cfg = config["monitors"]["ana_hello_blue"]
        if not cfg.get("enabled", True):
            return
        html = self.fetch(cfg["url"])
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        store.set_hash(self.state_key, sha256(sale_fingerprint(soup.get_text("\n", strip=True))))

    def check(self, config: dict, store: StateStore) -> list[Alert]:
        cfg = config["monitors"]["ana_hello_blue"]
        if not cfg.get("enabled", True):
            return []

        html = self.fetch(cfg["url"])
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        digest = sha256(sale_fingerprint(soup.get_text("\n", strip=True)))
        if not store.hash_changed(self.state_key, digest):
            return []

        text = normalize(soup.get_text(" ", strip=True))
        snippets = relevant_snippets(text, config)

        return [
            Alert(
                source=self.name,
                title="ANA Hello Blue Sale 有更新",
                message="澳洲出发→日本的 Hello Blue 促销页有变化，请查看是否覆盖你的回程日期。",
                url=cfg["url"],
                snippets=snippets,
            )
        ]


class RssDealSource(HttpSource):
    feed_key: str = "rss"

    def _parse_items(self, xml_text: str) -> list[dict[str, str]]:
        root = ET.fromstring(xml_text)
        items: list[dict[str, str]] = []
        for item in root.findall(".//item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = (item.findtext("description") or "").strip()
            guid = (item.findtext("guid") or link or title).strip()
            if title or link:
                items.append(
                    {"id": guid, "title": title, "link": link, "description": desc}
                )
        return items

    def _match_keywords(self, text: str, keywords: list[str]) -> bool:
        lower = text.lower()
        return any(k.lower() in lower for k in keywords)

    def record_baseline(self, config: dict, store: StateStore) -> None:
        cfg = config["monitors"][self.feed_key]
        if not cfg.get("enabled", True):
            return
        try:
            xml_text = self.fetch(cfg["url"])
        except requests.RequestException:
            return
        keywords = cfg.get("keywords", [])
        for item in self._parse_items(xml_text):
            blob = f"{item['title']} {item['description']}"
            if self._match_keywords(blob, keywords):
                store.mark_seen(self.name, item["id"])

    def check(self, config: dict, store: StateStore) -> list[Alert]:
        cfg = config["monitors"][self.feed_key]
        if not cfg.get("enabled", True):
            return []

        try:
            xml_text = self.fetch(cfg["url"])
        except requests.RequestException as exc:
            return [
                Alert(
                    source=self.name,
                    title=f"{self.name} 拉取失败",
                    message=str(exc),
                    url=cfg["url"],
                )
            ]

        keywords = cfg.get("keywords", [])
        alerts: list[Alert] = []
        for item in self._parse_items(xml_text):
            blob = f"{item['title']} {item['description']}"
            if not self._match_keywords(blob, keywords):
                continue
            if not store.mark_seen(self.name, item["id"]):
                continue
            snippets = find_snippets(blob, keywords, window=100, limit=3)
            alerts.append(
                Alert(
                    source=self.name,
                    title=item["title"][:140],
                    message=normalize(item["description"])[:400],
                    url=item["link"] or cfg["url"],
                    snippets=snippets,
                )
            )
        return alerts


class OzBargainRssSource(RssDealSource):
    name = "OzBargain"
    feed_key = "ozbargain_rss"


class RedditOzBargainSource(RssDealSource):
    name = "Reddit r/ozbargain"
    feed_key = "reddit_ozbargain"

    def fetch(self, url: str) -> str:
        resp = requests.get(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/atom+xml, application/rss+xml, text/xml",
            },
            timeout=45,
        )
        resp.raise_for_status()
        return resp.text


def all_sources() -> list[Source]:
    return [
        AnaTimesaleSource(),
        AnaHelloBlueSource(),
        OzBargainRssSource(),
        RedditOzBargainSource(),
    ]
