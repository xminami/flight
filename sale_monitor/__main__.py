"""Flight sale monitor entry point."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import yaml

from .notify import notify
from .sources import all_sources
from .store import StateStore
from .util import ROOT


def load_config(path: Path | None = None) -> dict:
    cfg_path = path or (ROOT / "config.yaml")
    with cfg_path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def run_once(config: dict, init: bool = False) -> int:
    store = StateStore()
    alerts = []

    if init:
        print("初始化：记录当前页面状态，不发送提醒…")

    for source in all_sources():
        try:
            if init:
                source.record_baseline(config, store)
                print(f"  ✓ {source.name} 已记录 baseline")
                continue
            found = source.check(config, store)
        except Exception as exc:  # noqa: BLE001
            print(f"[ERROR] {source.name}: {exc}", file=sys.stderr)
            continue

        if found:
            print(f"  ! {source.name}: {len(found)} 条新提醒")
            alerts.extend(found)
        else:
            print(f"  · {source.name}: 无变化")

    store.save()

    if not init:
        notify(alerts, config)

    return len(alerts)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass

    parser = argparse.ArgumentParser(
        description="监视 ANA / OzBargain 等渠道的澳洲↔日本机票促销"
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=ROOT / "config.yaml",
        help="配置文件路径",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="只检查一次（默认）",
    )
    parser.add_argument(
        "--daemon",
        action="store_true",
        help="按 config 中间隔循环检查",
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="首次运行：只建立 baseline，不弹通知",
    )
    args = parser.parse_args(argv)

    config = load_config(args.config)
    trip = config.get("trip", {})
    print(
        f"监视目标：{', '.join(trip.get('origin_cities', []))} → 东京，"
        f"回程约 {trip.get('return_date')} (±{trip.get('date_flex_days', 0)} 天)"
    )

    if args.init:
        run_once(config, init=True)
        print("\n完成。下次运行 --once 时，只有变化才会提醒。")
        return 0

    if args.daemon:
        interval = config.get("schedule", {}).get("interval_minutes", 360)
        print(f"Daemon 模式：每 {interval} 分钟检查一次 (Ctrl+C 停止)")
        while True:
            count = run_once(config)
            print(f"--- 本轮 {count} 条提醒，{interval} 分钟后继续 ---\n")
            time.sleep(interval * 60)
        return 0

    count = run_once(config)
    print(f"\n完成，共 {count} 条新提醒。日志见 sale_monitor/logs/alerts.log")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
