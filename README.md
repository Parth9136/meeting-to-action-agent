# Meeting-to-Action Agent

An end-to-end agentic AI project: upload a meeting recording (or paste a transcript) and the agent extracts decisions + action items, attaches **screen evidence**, creates/updates Jira tickets after human approval, and sends a Slack/email recap.

```
Recording / Transcript
        │
        ├── Audio ──> faster-whisper ──> timestamped transcript
        └── Video ──> sampled frames ──> vision descriptions (pointing words + intervals)
                                  │
                                  ▼
                    LLM structured extraction (or offline heuristic)
                                  │
                                  ▼
              Resolve owners / deadlines / existing Jira tickets
                                  │
                                  ▼
                    Review UI: quote + screenshot + confidence
                                  │
                      Approve / edit / reject
                                  │
                                  ▼
              Jira create or status update ──> Slack / email recap
```

---

## 1. Quickstart (no API keys needed)

Everything runs in **mock mode** by default: Jira writes go to `data/mock_jira.json`, Slack writes to `data/mock_slack.jsonl`, email writes to `data/mock_email.jsonl`. The extractor falls back to a deterministic heuristic when no LLM is configured, so you can test the full flow immediately.

### Windows PowerShell

```powershell
cd "C:\Users\hp\OneDrive\Documents\Default Project\meeting-to-action"

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

Copy-Item .env.example .env        # edit later; defaults work as-is
```

### Terminal 1 — backend

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Or simply run `.\run_backend.ps1`.

### Terminal 2 — review UI

```powershell
streamlit run ui/streamlit_app.py --server.port 8501
```

Or run `.\run_ui.ps1`.

Open:
- UI → http://localhost:8501
- API docs → http://localhost:8000/docs
- Health → http://localhost:8000/health

---

## 2. Try it

1. In the UI keep **Paste transcript** and click **Analyze meeting**.
2. Wait for status to become `review`.
3. You'll see tabs for actions, decisions, and open questions. Every item shows:
   - the exact **source quote**,
   - a **confidence score**,
   - a **screen-evidence thumbnail** when a video was uploaded,
   - a note when it matched an existing Jira ticket.
4. Edit anything that looks wrong, then click **Approve**.
5. Click **Send recap & finish**.
6. Inspect the mock outputs:

```powershell
Get-Content data/mock_jira.json
Get-Content data/mock_slack.jsonl
Get-Content data/mock_email.jsonl
```

Say *"I have completed the API integration"* and the agent will update the matched ticket to **Done** instead of creating a duplicate.

---

## 3. Connect real services

Edit `.env`:

### LLM — Groq (recommended, fast + free tier)

Create a key at https://console.groq.com/keys, then edit `.env`:

```
GROQ_API_KEY=gsk_your_key_here
OPENAI_BASE_URL=https://api.groq.com/openai/v1
MODEL=openai/gpt-oss-20b
VISION_MODEL=qwen/qwen3.8-27b
```

Groq is OpenAI-compatible, so our code uses the same SDK. `qwen/qwen3.8-27b` is the vision model used to read code/screenshots on screen. If you don't have a key yet, leave `GROQ_API_KEY` empty — the app falls back to a deterministic offline extractor so you can still test everything.

Other Groq text models you can try: `openai/gpt-oss-120b` (higher quality), `llama-3.3-70b-versatile`, `llama-3.1-8b-instant` (fastest).

### LLM — OpenAI (alternative)

```
OPENAI_API_KEY=sk-...
OPENAI_BASE_URL=https://api.openai.com/v1
MODEL=gpt-4o-mini
VISION_MODEL=gpt-4o-mini
```

### LLM — Local model via Ollama / LM Studio

```
OPENAI_API_KEY=ollama
OPENAI_BASE_URL=http://localhost:11434/v1
MODEL=llama3.1
VISION_MODEL=llava
```

### Jira

```
JIRA_MOCK=false
JIRA_URL=https://your-domain.atlassian.net
JIRA_EMAIL=you@company.com
JIRA_TOKEN=your-api-token
JIRA_PROJECT_KEY=DEV
JIRA_DONE_TRANSITION_ID=31
```

Create an API token at Atlassian → Account settings → Security → API tokens. The "Done" transition ID varies per workflow; check:

```
GET {JIRA_URL}/rest/api/2/issue/{key}/transitions
```

### Slack

```
SLACK_MOCK=false
SLACK_BOT_TOKEN=xoxb-...
SLACK_CHANNEL=#project-updates
```

Bot needs `chat:write` scope and must be invited to the channel.

### Email

```
EMAIL_MOCK=false
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=you@gmail.com
SMTP_PASSWORD=app-password
EMAIL_FROM=you@gmail.com
```

### Video / screen understanding

```
USE_VISION=true
FRAME_INTERVAL_SEC=5
MAX_FRAMES=24
```

Upload an `.mp4`. The agent:
- transcribes audio with **faster-whisper** (local, no API needed),
- samples frames around phrases like *"this function"*, *"here"*, *"look at this"*, plus regular intervals,
- asks the vision model to name the file/function/ticket/cursor target,
- attaches the nearest frame thumbnail to each action item.

This is deliberately **evidence-first**: the human verifies in seconds instead of rewatching the meeting.

---

## 4. API reference

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/api/meetings/transcript` | Analyze pasted text |
| POST | `/api/meetings/upload` | Upload audio/video |
| GET | `/api/meetings` | List meetings |
| GET | `/api/meetings/{id}` | Full result with items + frame paths |
| GET | `/api/meetings/{id}/events` | Agent trace |
| POST | `/api/items/{id}/approve` | Execute the item (Jira write) |
| POST | `/api/items/{id}/reject` | Mark rejected |
| POST | `/api/items/{id}/update` | Edit before approval |
| POST | `/api/meetings/{id}/finalize` | Send recap |

---

## 5. Evaluation

```powershell
pytest -q
```

With a meeting ID from the UI:

```powershell
python evals/evaluate.py <meeting_id> evals/labeled.json
```

Reports precision, recall, F1, owner accuracy and due-date coverage. Track **human override rate** in the UI as your real-world quality signal.

---

## 6. Optional: MCP server

```powershell
pip install mcp
python -m app.tools.mcp_server
```

Exposes `create_jira_issue`, `update_jira_status`, `send_slack_recap` as MCP tools so any MCP-capable agent can discover them.

---

## 7. Project structure

```
meeting-to-action/
├── app/
│   ├── main.py            FastAPI app
│   ├── config.py          env settings
│   ├── db.py              SQLite tables
│   ├── schemas.py         Pydantic models
│   ├── utils.py           ids, timestamps, trace events
│   ├── transcription.py   faster-whisper
│   ├── vision.py          frame sampling + descriptions
│   ├── extraction.py      LLM structured extraction + offline fallback
│   ├── resolver.py        date parsing, Jira fuzzy matching
│   ├── graph.py           agent pipeline / trace
│   ├── api/meetings.py    endpoints
│   └── tools/             jira, slack, email, optional MCP server
├── ui/streamlit_app.py    review UI
├── evals/                 sample meeting + scorer
├── tests/                 pytest
├── run_backend.ps1
├── run_ui.ps1
└── .env.example
```

---

## 8. Roadmap (what to add next)

- **Phase 2:** speaker diarization (`pyannote.audio`) so "I'll do it" maps to a named person automatically.
- **Phase 3:** recurring-meeting memory — check last week's open items and flag closures.
- **Phase 4:** blocker escalation, deadline conflict detection, next-meeting agenda generation.
- **Phase 5:** RBAC (junior items need approval; senior items auto-apply), audit log, analytics dashboard.
- **Phase 6:** ingest directly from Zoom/Meet/Teams via webhook instead of manual upload.

---

## 9. Troubleshooting (Windows)

- **`Activate.ps1` blocked** → run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.
- **faster-whisper model download fails** → check internet; the model caches under `%USERPROFILE%\.cache\huggingface`.
- **No speech detected** → the audio may be silent; try the paste-transcript mode.
- **Vision is slow** → lower `MAX_FRAMES` or set `USE_VISION=false`.
- **Wrong tickets created** → lower `MATCH_THRESHOLD` to require stronger matches; the review UI still lets you fix before approval.
