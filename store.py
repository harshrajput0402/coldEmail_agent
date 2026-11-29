"""Tiny CSV 'database' so we never email the same person twice."""
import csv
from datetime import datetime
from pathlib import Path

LOG = Path("sent_log.csv")
FIELDS = ["timestamp", "email", "status", "subject"]


def log(email: str, status: str, subject: str = "") -> None:
    is_new = not LOG.exists()
    with LOG.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow(
            {"timestamp": datetime.now().isoformat(timespec="seconds"),
             "email": email.lower(), "status": status, "subject": subject}
        )


def already_sent(email: str) -> bool:
    if not LOG.exists():
        return False
    with LOG.open(newline="", encoding="utf-8") as f:
        return any(r["email"] == email.lower() and r["status"] == "sent" for r in csv.DictReader(f))


def sent_today() -> int:
    if not LOG.exists():
        return 0
    today = datetime.now().date().isoformat()
    with LOG.open(newline="", encoding="utf-8") as f:
        return sum(1 for r in csv.DictReader(f)
                   if r["status"] == "sent" and r["timestamp"].startswith(today))
