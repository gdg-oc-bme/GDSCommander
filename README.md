# GDSCommander

The official Discord bot for **GDG on Campus BME** (formerly GDSC BME). It helps members learn about the club, answers questions using an AI knowledge base, automates meeting scheduling and reminders, and connects Discord with our Superthread workspace.

## What It Can Do (At a Glance)

- **AI Club Assistant (`/ask`):** Answers member questions using Google Gemini grounded strictly in the club's markdown docs in [`knowledge/`](knowledge/) via a hybrid RAG pipeline (semantic embeddings + keyword search).
- **Meeting Scheduling & Reminders (`/meeting`):** Lets Core Team members schedule team or 1-on-1 meetings in Discord with UTC-safe timestamps and automated `#meeting-plans` reminders (12h or 1h beforehand).
- **Superthread Integration (`/st_setup`, `/st_create`):** Links Discord accounts to Superthread and lets team members create board cards directly from Discord.
- **Club Info, Roles & Community:** Slash commands for club info, team descriptions, social links, tech trivia, event countdowns, and reaction-based role assignment.
- **Automated Background Tasks:** Welcomes new members, handles self-service nickname changes, sends weekly Sunday activity-log reminders to the Tech Team, and auto-syncs the `/ask` knowledge base.

---

## Quick Start

First, create a local `.env` file from the template and set at least `TOKEN` (your Discord bot token):

```bash
cp .env.example .env
```

> **Security Note:** Never commit `.env`, API keys, bot tokens, or server connection details (IPs, SSH keys). When contributing, use a separate test Discord bot token rather than the production token.

### Option 1: Local Development (`uv`)

Requires **Python 3.10 or 3.11** and [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python setup.py
```

### Option 2: Docker Compose (Production / Self-Hosting)

Run the bot in a container with SQLite data persisted in a named volume (`bot-data`):

```bash
docker compose up -d --build
```

Or build and run the container directly:

```bash
docker build -t gdscommander .
docker run --env-file .env gdscommander
```

---

## Hosting & Deployment

The production bot is hosted on an **Oracle Cloud** server running Docker Compose (`compose.yaml`), with the SQLite database persisted on the `bot-data` volume.

- **Automatic Updates:** A cron job on the server polls the configured GitHub branch every 5 minutes. When new commits are detected, it pulls the changes and rebuilds/restarts the container via `docker compose up -d --build`.
- **Deploying Changes:** Open a pull request and merge into the tracked deployment branch (`main` in production). Server access and `.env` credentials are managed privately by the Tech Team.

---

## Commands Reference

All commands are Discord slash commands (`/`) and sync automatically to every server the bot belongs to on startup.

### AI & Knowledge Base
| Command | Who Can Use It | Description |
| :--- | :--- | :--- |
| `/ask <question>` | Members (in allowed categories) | Ask a question about the club; answered by Gemini using `knowledge/` notes (30s per-user cooldown). |
| `/kb-status` | Core Team | Shows the current knowledge base source, git version, chunk/embedding counts, and last sync status. |
| `/kb-sync` | Core Team | Forces an immediate re-sync of the knowledge base without waiting for the 30-minute timer. |

### Core Team & Productivity
| Command | Who Can Use It | Description |
| :--- | :--- | :--- |
| `/meeting` | Core Team (in core/testing categories) | Interactive panel to schedule meetings for specific teams or people, with place/link details and automatic `#meeting-plans` reminders. |
| `/st_setup` | Team Members | Interactive wizard to link your Discord account to your Superthread user ID and default board. |
| `/st_create` | Team Members | Create a new task card on a Superthread board/column directly from Discord. |
| `/event` | Core Team | Create an event announcement with a live countdown. |
| `/create-role` | Core Team | Post a reaction-role message so members can self-assign roles. |

### Community & Club Info
| Command | Description |
| :--- | :--- |
| `/help` | Lists available bot commands. |
| `/about` | Overview of the club. |
| `/join <Member \| Core>` | Information on how to join as a Member or Core Team member. |
| `/tech-team`, `/solutions-team`, `/event-team`, `/social-media-team` | Descriptions of each club team. |
| `/website`, `/linktree`, `/instagram`, `/facebook`, `/linkedin` | Official club links and socials. |
| `/techtrivia` | Fetches and posts a tech trivia question. |

---

## Background Events & Automations

| Module | Trigger | Behavior |
| :--- | :--- | :--- |
| `events/welcomemessage.py` | Member joins server | Posts a welcome message in the welcome channel and DMs onboarding instructions. |
| `events/nameChange.py` | Message in `#username-change` | Updates the sender's server nickname (up to 32 chars), DMs confirmation, and cleans up the channel message. |
| `events/logReminder.py` | Weekly (Sundays, 12:00 Budapest time) | Pings the Tech Team to fill in their weekly activity logs. |
| `events/kbSync.py` | Startup + every 30 minutes | Pulls updated markdown notes for `/ask` and refreshes embeddings/FTS index. |
| `commands/meeting.py` | Background loop | Checks upcoming meetings in SQLite and posts reminders in `#meeting-plans`. |

---

## Project Structure

```text
GDSCommander/
├── setup.py               # Entrypoint: loads env, imports commands/events, initializes DB, starts bot
├── setup/__init__.py      # Creates the discord.py Bot instance and syncs slash commands on_ready
├── config.py              # Channel/category/role IDs, Superthread mappings, timezone, and AI/RAG settings
├── database.py            # SQLite schema & helpers (meetings, Superthread mappings, /ask users, KB chunks & FTS5)
├── commands/              # Slash command modules (ask, kb, meeting, superthread, teams, socials, etc.)
├── events/                # Discord event listeners & scheduled background loops
├── ai/
│   ├── gemini.py          # Google GenAI client (generation + embeddings)
│   ├── knowledge.py       # Markdown loader (GitHub API or local disk) and heading-aware chunk parser
│   ├── rag.py             # Hybrid retrieval (cosine similarity + SQLite FTS5 merged with RRF) & sync logic
│   ├── eval.py            # CLI tool to evaluate retrieval quality against ai/eval.yaml
│   └── eval.yaml          # Sample evaluation questions for tuning ASK_MIN_SCORE
├── knowledge/             # Public markdown docs used by /ask (see knowledge/README.md)
├── docs/                  # Design docs (e.g. docs/rag-plan.md)
├── tests/                 # Unit tests (pytest)
├── Dockerfile             # Production container image (Python 3.11 + uv)
├── compose.yaml           # Docker Compose config with persistent bot-data volume
└── pyproject.toml         # Project metadata & dependencies (locked in uv.lock)
```

---

## Deep Dive: `/ask` and the RAG Knowledge Base

`/ask` is designed to answer **only** from the markdown notes in [`knowledge/`](knowledge/). If the notes don't cover a question, the bot declines rather than hallucinating.

- **Hybrid Retrieval:** Every markdown file is chunked by heading and stored in SQLite with both a Gemini embedding vector (`gemini-embedding-001`, 768 dims) and a full-text search index (`kb_fts` using SQLite FTS5). Queries run both vector similarity and keyword search, then combine rankings with Reciprocal Rank Fusion (RRF).
- **Updating Knowledge (No Redeploy Needed):** Read [`knowledge/README.md`](knowledge/README.md) before adding notes (everything in `knowledge/` is public). Once a PR updating `knowledge/` is merged to `main`, the production bot picks it up automatically within ~30 minutes — or immediately when a Core Team member runs `/kb-sync`.
- **Source Switching:** In production (`ENV=PROD`), notes are fetched from GitHub (`gdg-oc-bme/GDSCommander`). Locally, the bot reads `./knowledge` from disk. Override this anytime with `KB_SOURCE=github` or `KB_SOURCE=local`.
- **Architecture Details:** See [`docs/rag-plan.md`](docs/rag-plan.md) for the full design rationale.

---

## Privacy & Security

- **No Secrets in Git:** Keep `.env`, Discord tokens, Gemini/Superthread/GitHub API keys, and server SSH/IP details strictly local and out of the repository.
- **Public Knowledge Base:** Everything under `knowledge/` is stored in this public repository — do not put private member data, internal passwords, or sensitive links there.
- **AI Privacy Notice (`/ask`):** `/ask` currently uses the Google Gemini free tier, where Google may use prompts and responses to improve its products. The bot displays a one-time notice reminding users not to share private or personal information when using `/ask`.

---

## Configuration & Environment Variables

Secrets and runtime toggles live in `.env` (see [`.env.example`](.env.example)):

| Variable | Required | Description |
| :--- | :--- | :--- |
| `TOKEN` | Yes | Discord bot token. |
| `GEMINI_API_KEY` | For `/ask` | Google AI Studio API key (`aistudio.google.com`). |
| `PERSONAL_API_TOKEN_SUPERTHREAD` | For `/st_create` | Superthread personal API token. |
| `GITHUB_TOKEN` | Optional | Only needed if the repo becomes private or to raise GitHub API rate limits during KB sync. |
| `KB_SOURCE` | Optional | `github` or `local`. Defaults to `github` when `ENV=PROD`, otherwise `local`. |
| `KB_BRANCH` | Optional | Branch to fetch `knowledge/` from when `KB_SOURCE=github` (default: `main`). |
| `ENV` | Optional | Set to `PROD` in Docker/production (skips `.env` auto-loading and defaults `KB_SOURCE` to `github`). |
| `DB_PATH` | Optional | Path to the SQLite database file (default: `gdscommander.db`; Docker uses `/app/data/gdscommander.db`). |
| `EVENT_LOGO`, `TECH_LOGO`, `SOLUTIONS_LOGO`, `SM_LOGO` | Optional | Image URLs used in team command embeds. |

Discord server-specific IDs (categories, reminder channels, roles), Superthread board/column IDs, and RAG tuning parameters (`ASK_MODEL`, `ASK_TOP_K`, `ASK_MIN_SCORE`, `ASK_COOLDOWN`) are configured in [`config.py`](config.py).

---

## Development & Testing

### Managing Dependencies
Edit `[project].dependencies` in `pyproject.toml`, then update the lockfile and environment:

```bash
uv lock
uv sync
```

Commit both `pyproject.toml` and `uv.lock`.

### Running Tests & Retrieval Evals

```bash
# Run unit tests
uv run pytest -q

# Check RAG retrieval quality against ai/eval.yaml (requires GEMINI_API_KEY)
uv run python -m ai.eval
```

---

## Gotchas & Caveats

- **Discord Privileged Intents Required:** The bot uses `message_content` and `members` intents (`setup/__init__.py`). When setting up a test bot in the Discord Developer Portal, enable **Message Content Intent** and **Server Members Intent** or startup will fail.
- **Hardcoded Server IDs:** Category, channel, and role IDs in [`config.py`](config.py) (and the welcome channel ID in `events/welcomemessage.py`) point to our main server. If you test on a personal Discord server, update `ASK_CATEGORY_IDS`, `MEETING_CATEGORY_IDS`, and reminder channel IDs locally (don't commit test IDs).
- **Slash Commands on New Servers:** Commands sync per-guild on startup (rather than globally, to prevent duplicate command entries). If you invite the bot to a new server, restart the bot once so the slash commands appear.
- **`KB_SOURCE=local` in Docker:** `.dockerignore` excludes `*.md`, which works fine in default Docker runs (`ENV=PROD` fetches `knowledge/` from GitHub). If you want to test `KB_SOURCE=local` inside Docker, mount `./knowledge:/app/knowledge:ro` into the container.
- **`api.py not found` Warning:** On startup, `setup.py` logs a warning that `api.py` was not found and skips the optional FastAPI bridge. This is normal and safe to ignore.
- **Gemini Free-Tier Rate Limits:** `/ask` runs on the Gemini free tier with a 30-second per-user cooldown (`ASK_COOLDOWN` in `config.py`). Heavy bursts can temporarily hit `429` quota errors.

---

## Feedback & Contributing

Open a pull request against `main` to propose changes, or reach out to us on our [Discord](https://discord.gg/VAwkGyHmw9)!
