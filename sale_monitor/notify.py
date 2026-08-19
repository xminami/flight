"""Desktop and log notifications."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .util import Alert, ROOT


def notify(alerts: list[Alert], config: dict) -> None:
    if not alerts:
        return

    notif = config.get("notifications", {})
    log_dir = ROOT / notif.get("log_dir", "logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "alerts.log"

    for alert in alerts:
        line = (
            f"[{datetime.now().isoformat(timespec='seconds')}] "
            f"{alert.source} | {alert.title} | {alert.url}\n"
            f"{alert.message}\n"
        )
        if alert.snippets:
            line += "--- snippets ---\n" + "\n".join(f"  • {s}" for s in alert.snippets)
        line += "\n" + ("=" * 60) + "\n"
        with log_path.open("a", encoding="utf-8") as f:
            f.write(line)

        print(line)

        if notif.get("desktop", True):
            _desktop(alert.title, _short(alert))


def _short(alert: Alert) -> str:
    body = alert.message
    if alert.snippets:
        body += "\n" + alert.snippets[0][:200]
    return body[:280]


def _desktop(title: str, message: str) -> None:
    try:
        from winotify import Notification

        toast = Notification(
            app_id="Flight Sale Monitor",
            title=title[:120],
            msg=message,
            duration="long",
        )
        toast.show()
    except Exception as exc:  # noqa: BLE001
        print(f"(desktop notification skipped: {exc})")
