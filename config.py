"""Central settings. Everything comes from environment variables (loaded from .env)."""
import os

from dotenv import load_dotenv

load_dotenv()

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-2.5-flash")
SENDER_NAME = os.getenv("SENDER_NAME", "").strip()
SENDER_BIO = os.getenv("SENDER_BIO", "").strip()


def require(name: str) -> str:
    """Return an env var or exit with a friendly message. Called lazily so --dry-run
    works without Gmail credentials."""
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Missing {name}. Copy .env.example to .env and fill it in.")
    return value

# Hard safety cap enforced inside agent.deliver() for BOTH the CLI and the web UI.
MAX_PER_DAY = int(os.getenv("MAX_PER_DAY", "20"))

# ---- Contact details that can go into an email (all optional) ----
LINKEDIN_URL = os.getenv("LINKEDIN_URL", "").strip()
GITHUB_URL = os.getenv("GITHUB_URL", "").strip()
PHONE = os.getenv("PHONE", "").strip()
RESUME_PATH = os.getenv("RESUME_PATH", "").strip()  # e.g. assets/resume.pdf

# What to include for each recipient type. EDIT THIS TABLE to change behaviour.
# (Anything not configured above is skipped automatically.)
INCLUDE = {
    "hr":      {"resume": True,  "linkedin": True, "github": True, "phone": True},
    "manager": {"resume": False, "linkedin": True, "github": True, "phone": False},
    "peer":    {"resume": False, "linkedin": True, "github": True, "phone": False},
}
