# Cold Email Agent (minimal, learning edition)

A small agent that drafts personalised cold emails to **HR**, **hiring managers**, and **peers**,
shows you each draft, and only sends after you type `y`.

**Stack (all free):** [uv](https://docs.astral.sh/uv/) · OpenAI Python SDK · Gemini / Groq / Ollama · Gmail SMTP

---

## 1. Quick start

```bash
# 0) install uv once (https://docs.astral.sh/uv/getting-started/installation/)
curl -LsSf https://astral.sh/uv/install.sh | sh        # macOS/Linux
# Windows PowerShell: powershell -c "irm https://astral.sh/uv/install.ps1 | iex"

# 1) unzip, enter the folder, install dependencies (uv creates .venv for you)
cd cold-email-agent
uv sync

# 2) create your config
cp .env.example .env        # then edit .env (see section 2)

# 3) edit contacts.csv with real people (see section 3)

# 4) SAFE first run: drafts only, nothing is sent
uv run main.py --dry-run

# 5) real run: asks "Send this email? [y/N]" for every draft
uv run main.py
```

Useful flags: `--limit 3` (max contacts per run), `--delay 10` (seconds between contacts), `--contacts other.csv`.

---

## 2. Configure `.env`

| Variable | What it is |
|---|---|
| `LLM_API_KEY` | Free key from [Google AI Studio](https://aistudio.google.com/apikey) (Gemini) or [Groq](https://console.groq.com/keys). For Ollama use any text, e.g. `ollama`. |
| `LLM_BASE_URL` | Provider's OpenAI-compatible endpoint. Pre-filled options are in `.env.example`. |
| `LLM_MODEL` | Model name. If a model is retired, check your provider's model list and change this one line. |
| `GMAIL_ADDRESS` | Your Gmail address. |
| `GMAIL_APP_PASSWORD` | **Not** your normal password. Turn on 2-Step Verification, then Google Account → Security → App passwords. |
| `SENDER_NAME`, `SENDER_BIO` | Who you are. The agent may only use facts from here, so write 2–3 concrete sentences (skills, one project, what you want). |

Switching providers = change 3 lines in `.env`. No code changes. That's the benefit of the OpenAI SDK's `base_url`.

> The model must support **tool calling**. Gemini 2.5 Flash, Groq Llama 3.3 70B and Ollama `llama3.1` do. Tiny local models often don't.

## 3. Prepare `contacts.csv`

```
name,email,role,company,note
Priya Sharma,priya@acme.com,hr,Acme Corp,Hiring backend engineers in Noida
```

- `role` must be `hr`, `manager`, or `peer`. It selects the prompt style.
- `note` is the most important column: one **specific, true** detail (their blog post, team, tech, talk). Personalisation beats prompt tricks.
- Replace the sample `example.com` rows before a real run.

---

## 4. How it works

```
contacts.csv ─► main.py ─► for each contact:
                              │ skip if role invalid / already emailed (store.py)
                              ▼
                          agent.py  ──►  LLM (prompts.py: system + persona + your bio)
                              ▲              │ replies with a TOOL CALL
                              │              ▼
                              │     submit_draft(subject, body)   or   skip_contact(reason)
                              │              │
                              └── our code runs the tool ◄───────┘
                                     │ preview → you type y/N → mailer.py (Gmail SMTP) → sent_log.csv
```

### The agent loop in plain words
1. We give the LLM two **tools** described as JSON schemas: `submit_draft` and `skip_contact`.
2. The LLM doesn't send anything itself. It answers with *"I want to call submit_draft with this subject/body"*.
3. **Our Python code** performs that action, and returns a result to the model.
4. We stop as soon as a final action happens (`sent`, `rejected`, `skipped`, `dry_run`) or after `MAX_STEPS`.

The model makes one real decision: **write and send, or skip** if it lacks enough genuine info.

### Deliberate design choices (worth understanding)
- **Recipient comes from the CSV, never from the model.** The model can't be tricked into emailing someone else.
- **Human approval gate** in code. The LLM cannot bypass it.
- **Signature + opt-out line are added by code**, not by the LLM, so they're always correct.
- **Duplicate check is plain code** (`store.py`), not an LLM tool. Don't use an LLM for things a `if` statement can do.
- **Persona prompts** (`prompts.py`) hold the cold-email strategy for each audience.

### File guide
| File | Purpose |
|---|---|
| `main.py` | CLI: reads CSV, validates, loops over contacts, handles `--dry-run/--limit/--delay` |
| `agent.py` | `generate_draft()` (LLM proposes) + `deliver()` (code sends, with safety checks) + CLI flow. **Read this first.** |
| `app.py` | Streamlit web UI: password gate, contacts table, draft, edit, send |
| `prompts.py` | System prompt, the 3 persona prompts, and `build_task()` |
| `mailer.py` | Gmail SMTP sender (standard library) |
| `store.py` | `sent_log.csv` read/write so nobody gets emailed twice |
| `config.py` | Loads `.env`, fails with clear messages |
| `contacts.csv` | Your recipients |
| `.env.example` | Template for secrets (copy to `.env`, never commit) |
| `pyproject.toml` | uv project file: `openai`, `python-dotenv`, `streamlit` |
| `requirements.txt` | Copy of the dependencies for hosts that want this file |

### uv cheat-sheet
| Command | What it does |
|---|---|
| `uv sync` | Create `.venv` and install everything in `pyproject.toml` (also writes `uv.lock`) |
| `uv run main.py` | Run inside that environment, no activate step |
| `uv add <package>` | Add a dependency |
| `uv remove <package>` | Remove one |

---

## 5. Experiments to learn (in order)
1. Run `--dry-run` and change a persona in `prompts.py`. Compare the drafts.
2. Remove the `note` for one contact and see whether the agent calls `skip_contact`.
3. Add a third tool, e.g. `save_draft(subject, body)` that writes to a file instead of sending.
4. Add a `follow_up` command: read `sent_log.csv`, find emails older than 5 days, and draft a short follow-up.
5. Add resume attachment: in `mailer.py`, use `msg.add_attachment(...)`.
6. Move to the [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) once you understand this manual loop.

## 6. Troubleshooting
| Problem | Fix |
|---|---|
| `Missing LLM_API_KEY` | `.env` not created or in the wrong folder (it must sit next to `main.py`). |
| `SMTPAuthenticationError 535` | You used your normal password. Use a Gmail **App Password** (needs 2-Step Verification). |
| `404` / `model not found` | Change `LLM_MODEL` in `.env` to a model your provider currently lists. |
| `429` rate limit | Increase `--delay`, lower `--limit`. |
| `[agent] no tool call ...` | Model ignored the tools. Try a stronger model or stricter prompt. |
| Emails land in spam | Send few emails, keep them personal, don't paste links or attachments in first contact. |

## 7. Responsible use
- Send only to people with a plausible professional reason to hear from you; keep volume low (≈20/day max from a personal Gmail).
- Keep the opt-out line, and honour "no thanks" by removing that person from `contacts.csv`.
- Never commit `.env`. Never hardcode keys.
- Anti-spam laws (CAN-SPAM, GDPR, India's DPDP Act) can apply to commercial email. Individual job outreach is generally low-risk, but know your local rules.

---

# Part 2: Web UI, GitHub, Deploy

## Run the UI locally
```bash
uv sync
uv run streamlit run app.py     # opens http://localhost:8501
```
`APP_PASSWORD` must be in `.env`. The app refuses to start without one.

**UI flow:** password → edit/upload contacts → pick a person → *Generate draft* → edit subject/body → *Send email*.

## Upload to GitHub
```bash
uv sync                      # creates uv.lock; commit it so installs are reproducible
git init
git add .
git status                   # CHECK: .env must NOT appear in this list
git commit -m "Cold email agent"
git branch -M main
```
Create an **empty private** repo on github.com (no README/license), then:
```bash
git remote add origin https://github.com/<your-username>/cold-email-agent.git
git push -u origin main
```
Or with the GitHub CLI: `gh repo create cold-email-agent --private --source=. --push`

If a secret was ever committed, **rotate it** (new API key / new App Password). Deleting the file is not enough, because Git history keeps it.

## Deploy free on Streamlit Community Cloud
1. Go to https://share.streamlit.io and sign in with GitHub (grant access to the repo, private is fine).
2. **Create app** → pick the repo, branch `main`, main file `app.py`.
3. **Advanced settings → Secrets:** paste the contents of `.streamlit/secrets.toml.example` with your real values.
   Top-level secrets are exposed to the app as environment variables, so `config.py` works unchanged.
4. **Deploy.** Every `git push` to `main` redeploys automatically.

Other free-ish hosts that also work: Hugging Face Spaces (Streamlit/Docker), Render, Railway.

## Know these limits before going public
| Issue | Why | Fix |
|---|---|---|
| Anyone with the URL could send as you | The app uses your Gmail | Password gate (built in), keep repo private, rotate password if shared |
| `sent_log.csv` resets | Free hosts have a temporary disk, so the duplicate check and daily cap reset on restart | Store the log in a free DB (Supabase, Google Sheets, Turso) |
| Gmail limits | Personal Gmail throttles bulk sending | Keep `MAX_PER_DAY` low |
| Shared API key | Everyone using the app spends your free quota | Keep it for yourself, or let users paste their own key |

## Ideas to extend
- **Persistent log** in Supabase/SQLite-on-volume (fixes the table above)
- **Follow-up generator** for people with status `sent` older than 5 days
- **Research tool** (non-terminal): fetch the company's "About" page so the model can personalise from real text, and this is where the agent loop really starts to matter
- **Reply tracking** by reading Gmail over IMAP and marking people as `replied`
- **Tests + CI**: a small pytest file and a GitHub Actions workflow running `uv sync && uv run pytest`
- **Better UI**: batch mode (generate all drafts, tick the ones to send); later a FastAPI backend + React frontend
