# FinMail — AI Email Financial Intelligence System

> A production-grade, fully agentic AI system that monitors your inbox 24/7, detects finance-related emails, extracts structured data, generates reports, and sends notifications — **no database required**.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────┐
│                    FastAPI (Port 8000)                  │
│  GET /emails  GET /finance  GET /reports  POST /trigger │
└─────────────────────┬───────────────────────────────────┘
                      │
┌─────────────────────▼───────────────────────────────────┐
│                 Celery Worker + Beat                    │
│  ┌──────────────┐  ┌────────────────┐  ┌─────────────┐ │
│  │ Email Scan   │  │ process_email  │  │ Daily Report│ │
│  │ (every 90s)  │  │ (per email)    │  │ (midnight)  │ │
│  └──────┬───────┘  └───────┬────────┘  └──────┬──────┘ │
└─────────│──────────────────│───────────────────│────────┘
          │                  │                   │
┌─────────▼──────────────────▼───────────────────▼────────┐
│                    Services Layer                        │
│  IMAPEmailService  FinanceAgent  ReportAgent  Notifier  │
└─────────────────────────────────────────────────────────┘
          │                  │                   │
┌─────────▼──────┐  ┌────────▼────────┐  ┌──────▼───────┐
│  Gmail / IMAP  │  │  OpenAI GPT-4o  │  │  File Store  │
│  (email fetch) │  │  (LangChain)    │  │  JSON / .md  │
└────────────────┘  └─────────────────┘  └──────────────┘
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Web Framework | FastAPI 0.111 |
| AI Orchestration | LangChain + OpenAI GPT-4o-mini |
| Task Queue | Celery 5.3 |
| Broker + Backend | Redis 7 |
| Email Integration | IMAP (Gmail compatible) |
| Storage | File-based JSON (no DB) |
| Scheduler | Celery Beat |
| Deployment | Docker + Docker Compose |
| Language | Python 3.11+ |

---

## Project Structure

```
backend/
├── app/
│   ├── api/
│   │   └── routes.py           # FastAPI route definitions
│   ├── agents/
│   │   ├── finance_agent.py    # LangChain email classification + extraction
│   │   └── report_agent.py     # LLM-powered report generation
│   ├── services/
│   │   ├── email_service.py    # IMAP email fetching + parsing
│   │   └── notification_service.py  # Email / Telegram / Console alerts
│   ├── workers/
│   │   ├── celery_app.py       # Celery config + Beat schedule
│   │   └── tasks.py            # Celery task definitions
│   ├── storage/
│   │   └── file_store.py       # Thread-safe JSON file operations
│   ├── utils/
│   │   └── logger.py           # Rotating file + stdout logger
│   └── config.py               # Pydantic settings (env-based)
│
├── data/
│   ├── emails.json             # All processed emails (append-only)
│   ├── finance.json            # Finance-related emails + extracted data
│   └── reports/                # Generated .md reports
│       └── daily_20240610.md   # Sample daily report
│
├── logs/
│   └── app.log                 # Rotating application log
│
├── tests/
│   ├── conftest.py             # Pytest fixtures
│   ├── test_storage.py         # File store + concurrency tests
│   ├── test_email_parsing.py   # IMAP parsing tests (no live connection)
│   ├── test_finance_agent.py   # AI agent tests (LLM mocked)
│   └── test_api.py             # FastAPI endpoint tests
│
├── celery_worker.py            # Celery worker entry point
├── main.py                     # FastAPI application entry point
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── pytest.ini
```

---

## Quick Start

### Option A — Docker (Recommended)

**1. Clone and configure**
```bash
git clone <repo-url> && cd backend
cp .env.example .env
# Edit .env with your credentials (see Configuration section)
```

**2. Start all services**
```bash
docker compose up --build
```

This starts:
- `api` → FastAPI on http://localhost:8000
- `worker` → Celery worker (processes emails + runs AI)
- `beat` → Celery Beat scheduler (polls every 90s, daily report at midnight)
- `redis` → Message broker + result backend
- `flower` → Celery monitoring UI on http://localhost:5555

**3. Verify**
```bash
curl http://localhost:8000/health
# → {"status":"ok","timestamp":"...","version":"1.0.0"}
```

---

### Option B — Manual (Local Development)

**Prerequisites:** Python 3.11+, Redis running locally

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# Edit .env — set REDIS_URL=redis://localhost:6379/0

# 3. Start FastAPI
uvicorn main:app --reload --port 8000

# 4. Start Celery worker (new terminal)
celery -A celery_worker.celery_app worker --loglevel=info

# 5. Start Celery Beat scheduler (new terminal)
celery -A celery_worker.celery_app beat --loglevel=info
```

---

## Configuration

Copy `.env.example` to `.env` and fill in:

```env
# Required
OPENAI_API_KEY=sk-...           # Your OpenAI API key

# Gmail / IMAP
EMAIL_ADDRESS=you@gmail.com
EMAIL_PASSWORD=xxxx xxxx xxxx xxxx   # Gmail App Password (not your main password)
IMAP_SERVER=imap.gmail.com
IMAP_PORT=993

# Alert destination email
NOTIFY_EMAIL=alerts@yourcompany.com

# Telegram (optional — leave blank to skip)
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

# Redis
REDIS_URL=redis://redis:6379/0     # Use redis://localhost:6379/0 for local

# Tuning
POLL_INTERVAL_SECONDS=90          # How often to check inbox
OPENAI_MODEL=gpt-4o-mini          # Or gpt-4o for higher quality
```

### Gmail Setup
1. Enable IMAP in Gmail Settings → See All Settings → Forwarding and POP/IMAP
2. Generate an **App Password**: Google Account → Security → 2-Step Verification → App passwords
3. Use the 16-character App Password as `EMAIL_PASSWORD`

---

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | System health check |
| GET | `/emails` | List all processed emails (paginated) |
| GET | `/emails?limit=N&skip=M` | Paginated email list |
| GET | `/finance` | List finance-related emails + extracted data |
| GET | `/finance?category=bill&urgency=high` | Filtered finance records |
| GET | `/reports` | List all generated reports |
| GET | `/reports/daily` | Today's daily report (generates on-demand) |
| GET | `/reports/weekly` | This week's report |
| POST | `/trigger/manual-scan` | Trigger an immediate email scan |
| POST | `/trigger/daily-report` | Trigger an immediate report generation |

Interactive docs: http://localhost:8000/docs

---

## Processing Pipeline

```
 Inbox (IMAP)
      │
      ▼
 fetch_unread()  ←── Celery Beat (every 90s)
      │
      ▼
 process_email (Celery Task)
      │
      ├─── Duplicate check (message_id)
      │
      ├─── Save to data/emails.json
      │
      ▼
 FinanceAgent.analyse()  ←── GPT-4o-mini via LangChain
      │
      ├── is_finance_related = False ──→ Log & skip
      │
      └── is_finance_related = True
              │
              ├─── Save to data/finance.json
              │
              └─── send_finance_alert()
                        │
                        ├── Console log (always)
                        ├── Email SMTP (if configured)
                        └── Telegram (if configured)
```

---

## AI Extraction Schema

The LangChain agent extracts this structure from each email:

```json
{
  "is_finance_related": true,
  "amount": 247.83,
  "currency": "USD",
  "sender": "billing@amazon.com",
  "category": "bill",
  "date": "2024-06-01",
  "urgency": "low",
  "summary": "AWS monthly invoice for $247.83 charged automatically.",
  "fraud_indicators": []
}
```

**Categories:** `bill`, `salary`, `expense`, `fraud_alert`, `investment`, `transfer`, `refund`, `subscription`, `tax`, `insurance`, `loan`, `other`

**Urgency levels:** `low`, `medium`, `high`, `critical`

---

## Scheduling

| Task | Schedule |
|------|----------|
| Email scan | Every 90 seconds (configurable) |
| Daily report | Every day at 00:05 UTC |
| Weekly report | Every Sunday at 01:00 UTC |

---

## Running Tests

```bash
# Install test deps (included in requirements.txt)
pip install -r requirements.txt

# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=term-missing

# Run specific test file
pytest tests/test_finance_agent.py -v
```

**Note:** Tests mock the LLM and IMAP connections — no real API keys or email accounts needed.

---

## Monitoring

**Flower (Celery UI):** http://localhost:5555
- View active/completed/failed tasks
- Monitor worker health
- Retry failed tasks

**Logs:** `logs/app.log` (rotating, 10MB max, 5 backups)

---

## Extending to a Real Database

The `file_store.py` module is the only storage abstraction. To swap in PostgreSQL or MongoDB:

1. Create `app/storage/db_store.py` with the same function signatures:
   - `append_record(collection, record) → dict`
   - `read_all(collection) → list[dict]`
   - `find_by_field(collection, field, value) → list[dict]`
   - `record_exists(collection, field, value) → bool`

2. Update `app/config.py` to point to the new store.
3. No changes needed in agents, tasks, or routes.

---

## Optional Advanced Features

### PDF Attachment Parsing
Install `pypdf` (included in requirements). Add to `email_service.py`:
```python
from pypdf import PdfReader
# Extract text from base64-decoded attachments
```

### Duplicate Detection
Already implemented via `record_exists(emails_file, "message_id", ...)` in `tasks.py`.

### Basic Fraud Scoring
The agent already returns `fraud_indicators` — add a scoring field to auto-escalate emails with 2+ indicators to urgency=`critical`.

---

## Sample Data

The repository ships with realistic sample data in `data/`:

- `data/emails.json` — 3 sample emails (bill, fraud, non-finance)
- `data/finance.json` — 2 extracted finance records
- `data/reports/daily_20240610.md` — Sample AI-generated daily report

---

## Security Notes

- Never commit `.env` — it's in `.gitignore`
- Use Gmail **App Passwords**, never your main Gmail password
- OpenAI key has spend limits — set them at platform.openai.com
- The API has no auth by default — add an API key middleware for production
