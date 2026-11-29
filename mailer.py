"""Sending email through Gmail SMTP (standard library only)."""
import smtplib
from email.message import EmailMessage
from pathlib import Path

from config import SENDER_NAME, require

# comment here 


def send_email(to: str, subject: str, body: str,
               attachment_path: str | None = None, attachment_name: str | None = None) -> None:
    sender = require("GMAIL_ADDRESS")
    # Google shows app passwords with spaces; SMTP wants them without.
    password = require("GMAIL_APP_PASSWORD").replace(" ", "")

    msg = EmailMessage()
    msg["From"] = f"{SENDER_NAME} <{sender}>" if SENDER_NAME else sender
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)

    if attachment_path:  # resume PDF
        msg.add_attachment(
            Path(attachment_path).read_bytes(),
            maintype="application", subtype="pdf",
            filename=attachment_name or Path(attachment_path).name,
        )

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(sender, password)
        server.send_message(msg)
