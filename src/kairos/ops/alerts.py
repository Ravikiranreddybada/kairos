"""Render a stockout-risk digest and optionally deliver it over authenticated SMTP."""
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage

from kairos.bootstrap import System


def stockout_digest(system: System, store: str, risk_threshold: float) -> str:
    work = system.forecasts.reorder_worklist(store, top_k=25)
    items = [row for row in work["items"] if row["stockout_probability"] >= risk_threshold]
    lines = [f"Stockout risk at {store}", f"Forecast run {work['run_id']}", ""]
    if not items:
        lines.append(f"No SKUs with modeled risk of {risk_threshold:.0%} or higher.")
    for item in items:
        lines.append(f"{item['sku_id']}  risk {item['stockout_probability']:.0%}  suggested {item['order_qty']:g} units")
    return "\n".join(lines)


def send_digest(system: System, title: str, body: str) -> None:
    settings = system.settings
    if not settings.smtp_host or not settings.alert_from or not settings.alert_to:
        raise ValueError("configure SMTP host, alert sender and alert recipients before sending")
    if bool(settings.smtp_user) != bool(settings.smtp_password):
        raise ValueError("configure both SMTP username and password")
    message = EmailMessage()
    message["Subject"] = title
    message["From"] = settings.alert_from
    message["To"] = ", ".join(settings.alert_to)
    message.set_content(body)
    with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15, context=ssl.create_default_context()) as client:
        if settings.smtp_user and settings.smtp_password:
            client.login(settings.smtp_user, settings.smtp_password)
        client.send_message(message)
