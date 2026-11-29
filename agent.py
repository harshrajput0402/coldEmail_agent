"""The agent core, shared by the CLI (main.py) and the web UI (app.py).

Two clearly separated jobs:

  generate_draft()  -> the LLM DECIDES: write an email, or skip this person.
                       It only *proposes*. It never sends anything.
  deliver()         -> plain CODE sends the email, after safety checks.

"LLM proposes, code disposes." Your approval (a y/N prompt in the CLI, a Send
button in the UI) always sits between the two.
"""
import json
import re
from pathlib import Path

from openai import OpenAI

import mailer
import store
from config import (GITHUB_URL, INCLUDE, LINKEDIN_URL, LLM_BASE_URL, LLM_MODEL, MAX_PER_DAY,
                    PHONE, RESUME_PATH, SENDER_BIO, SENDER_NAME, require)
from prompts import SYSTEM_PROMPT, build_task

MAX_STEPS = 4
OPT_OUT = "If this isn't relevant, just reply 'no thanks' and I won't email again."

# Tools the model can call (JSON Schema). Both are "terminal": calling one ends the run.
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "submit_draft",
            "description": "Submit the finished cold email for the current recipient.",
            "parameters": {
                "type": "object",
                "properties": {
                    "subject": {"type": "string", "description": "Email subject line"},
                    "body": {"type": "string", "description": "Plain-text email body, no signature"},
                },
                "required": ["subject", "body"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "skip_contact",
            "description": "Do not email this person because there is not enough info to write something genuine.",
            "parameters": {
                "type": "object",
                "properties": {"reason": {"type": "string", "description": "Why you are skipping"}},
                "required": ["reason"],
            },
        },
    },
]


def get_client() -> OpenAI:
    # The OpenAI SDK works with any OpenAI-compatible provider: just change base_url.
    return OpenAI(api_key=require("LLM_API_KEY"), base_url=LLM_BASE_URL)


MAX_RESUME_BYTES = 500_000  # big attachments hurt deliverability


def resume_filename(sender_name: str = SENDER_NAME) -> str:
    """Clean attachment name, e.g. 'Priya_Sharma_Resume.pdf'."""
    stem = re.sub(r"\W+", "_", sender_name).strip("_")
    return f"{stem}_Resume.pdf" if stem else "Resume.pdf"


def check_resume(path: str) -> None:
    """Raise ValueError unless the file is a reasonably small, real PDF."""
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"Resume not found: {path}")
    if p.suffix.lower() != ".pdf":
        raise ValueError("Resume must be a .pdf file.")
    if p.stat().st_size > MAX_RESUME_BYTES:
        raise ValueError(f"Resume is {p.stat().st_size // 1000} KB; compress it below "
                         f"{MAX_RESUME_BYTES // 1000} KB to avoid spam filters.")
    with p.open("rb") as f:
        if f.read(4) != b"%PDF":
            raise ValueError("That file does not look like a real PDF.")


def resolve_options(role: str, overrides: dict | None = None, resume_path: str = RESUME_PATH) -> dict:
    """What goes into the email: role defaults (config.INCLUDE) + overrides,
    minus anything that isn't configured in .env."""
    opts = dict(INCLUDE[role])
    opts.update(overrides or {})
    available = {
        "resume": bool(resume_path) and Path(resume_path).is_file(),
        "linkedin": bool(LINKEDIN_URL), "github": bool(GITHUB_URL), "phone": bool(PHONE),
    }
    for key, ok in available.items():
        if opts.get(key) and not ok:
            print(f"[warn] '{key}' is wanted for {role} but is not set in .env; skipping it.")
            opts[key] = False
    return opts


def final_body(body: str, sender_name: str = SENDER_NAME, opts: dict | None = None) -> str:
    """Code (not the LLM) builds the signature, links, phone and opt-out line."""
    opts = opts or {}
    sig = ["Best,", sender_name]
    if opts.get("linkedin") and LINKEDIN_URL:
        sig.append(f"LinkedIn: {LINKEDIN_URL}")
    if opts.get("github") and GITHUB_URL:
        sig.append(f"GitHub: {GITHUB_URL}")
    if opts.get("phone") and PHONE:
        sig.append(f"Phone: {PHONE}")
    return f"{body.strip()}\n\n" + "\n".join(x for x in sig if x) + f"\n\n--\n{OPT_OUT}"


def generate_draft(contact: dict, sender_name: str = SENDER_NAME, sender_bio: str = SENDER_BIO,
                   opts: dict | None = None) -> dict:
    """Ask the LLM what to do. Returns one of:
       {"action": "send", "subject": ..., "body": ...}
       {"action": "skip", "reason": ...}
       {"action": "none", "text": ...}      (model answered without calling a tool)
    Nothing is sent here."""
    opts = opts if opts is not None else resolve_options(contact["role"])
    client = get_client()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_task(contact, sender_name, sender_bio, bool(opts.get('resume')))},
    ]
    for _ in range(MAX_STEPS):
        response = client.chat.completions.create(
            model=LLM_MODEL, messages=messages, tools=TOOLS, tool_choice="auto"
        )
        msg = response.choices[0].message
        messages.append(msg.model_dump(exclude_none=True))

        if not msg.tool_calls:
            return {"action": "none", "text": msg.content or ""}

        for call in msg.tool_calls:
            args = json.loads(call.function.arguments)
            if call.function.name == "submit_draft":
                return {"action": "send", "subject": args["subject"].strip(), "body": args["body"].strip()}
            if call.function.name == "skip_contact":
                return {"action": "skip", "reason": args.get("reason", "")}
            # Unknown tool: tell the model and let it try again (non-terminal step).
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": f"Unknown tool {call.function.name}"})
    return {"action": "none", "text": "Model did not finish within MAX_STEPS."}


def deliver(to: str, subject: str, body: str, sender_name: str = SENDER_NAME,
            opts: dict | None = None, resume_path: str = RESUME_PATH) -> None:
    """Send for real. All hard safety rules live here, so neither the CLI nor the UI can skip them."""
    opts = opts or {}
    if "@" not in to:
        raise ValueError(f"'{to}' is not a valid email address.")
    if store.already_sent(to):
        raise ValueError(f"You already emailed {to}.")
    if store.sent_today() >= MAX_PER_DAY:
        raise RuntimeError(f"Daily cap reached ({MAX_PER_DAY}). Try again tomorrow.")

    attach = bool(opts.get("resume") and resume_path)
    if attach:
        check_resume(resume_path)
    mailer.send_email(to, subject, final_body(body, sender_name, opts),
                      resume_path if attach else None, resume_filename(sender_name))
    store.log(to, "sent", subject)


def run_agent(contact: dict, dry_run: bool = False) -> str:
    """CLI flow for ONE contact: draft -> preview -> y/N -> send. Returns the final status."""
    to = contact["email"]  # recipient comes from the CSV, never from the model
    opts = resolve_options(contact["role"])
    draft = generate_draft(contact, opts=opts)

    if draft["action"] == "skip":
        print(f"[agent] skipped {to}: {draft['reason']}")
        store.log(to, "skipped", draft["reason"])
        return "skipped"
    if draft["action"] == "none":
        print(f"[agent] no tool call for {to}: {draft['text']}")
        return "no_action"

    print("\n" + "=" * 60)
    print(f"TO:      {contact['name']} <{to}>  ({contact['role']})")
    print(f"SUBJECT: {draft['subject']}")
    if opts["resume"]:
        print(f"ATTACH:  {resume_filename()}")
    print()
    print(final_body(draft["body"], SENDER_NAME, opts))
    print("=" * 60)

    if dry_run:
        print("[dry-run] not sent.")
        return "dry_run"
    if input("Send this email? [y/N] ").strip().lower() != "y":
        store.log(to, "rejected", draft["subject"])
        return "rejected"
    deliver(to, draft["subject"], draft["body"], SENDER_NAME, opts)
    print("Sent.")
    return "sent"
