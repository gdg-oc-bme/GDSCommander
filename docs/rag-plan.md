# /ask RAG plan

Status (2 December 2026), branch `feature/llm-ask`:
- **Built:** the public tier, which is build steps 1–4 plus the eval script. It covers `knowledge/`, GitHub/local sync, hybrid search, the score gate, `NO_ANSWER`, linked sources, `/kb-status`, `/kb-sync` and tests.
- **Not yet:** the CI check and CODEOWNERS, threshold tuning with a real key (`uv run python -m ai.eval`), and the `python:3.11-slim` FTS5 check.
- **Future work:** the core tier (everything about `knowledge-core`, the per-tier categories and the second key) waits until the team decides on Gemini privacy.

Differences from the plan below:
- The source is one `KB_REPO`/`KB_PATH`, not `KB_SOURCES`.
- There's no `audience` column yet; add it with the existing `ALTER TABLE` pattern when core comes.
- The score gate uses cosine similarity alone whenever the question could be embedded. Keyword search only decides when embedding fails, because one shared word ("Hungarian") let off-topic questions through.
- `[n]` citation markers are removed from the shown answer, since the footer links the sources.

## Goal

`/ask` answers questions about GDGoC BME **only** from markdown notes the club keeps on GitHub. If the notes don't cover a question, the bot says it doesn't know. It doesn't guess.

There are two kinds of notes:
- **public**: anyone in the community channels can be told this (the club, joining, events, socials).
- **core**: only core team members can be told this, and only in core team channels (internal processes, who to ask for what, tools, plans).

## What's already there (commit 5ffccd6), and we keep it

The first `/ask` already does most of the plumbing. RAG goes behind it; nothing gets rewritten from scratch.

| Existing piece | Kept as is | Small change |
|---|---|---|
| `ai/gemini.py` `client()` (cached `genai.Client`, created lazily) | the one Gemini client, used for answers **and** embeddings | none |
| `ai/gemini.py` `answer(question, chunks)` and `RULES` | same function and signature, same model setting `ASK_MODEL` | numbered context, `NO_ANSWER` sentinel, today's date, temperature 0.3 → about 0.1 |
| `ai/rag.py` `Chunk` + `retrieve(question, k)` | same dataclass and function, `ask.py` keeps calling it | `Chunk` gains `heading`, `url`, `audience`; `retrieve` gains an `audience` argument |
| `commands/ask.py` checks: channel category, cooldown (`last_asked`), missing key, 30 s timeout, 429 → "out of quota", 2000-character cap, sources footer | all kept | category check also decides the tier; handles `NO_ANSWER`; footer becomes links |
| `NOTICE` + `database.first_ask()` | kept | wording updated to match the paid/free choice (Gemini and privacy below) |
| `database.py` SQLite at `DB_PATH` on the `bot-data` volume, `init_db()` pattern | the knowledge index goes in the same database | new `kb_*` tables |
| `bot_config` table | stores the last synced commit SHAs | none |
| `events/logReminder.py` `tasks.loop` + start once on `on_ready` | same pattern for the sync loop | new file `events/kbSync.py` |
| Role-by-name checks (`createRole.py`, `MEETING_EVERYONE_ROLE = "Core Team"`) | same way to recognise core members | none |
| `aiohttp` (comes with discord.py) | GitHub calls; no `requests` in async code | none |

The only new dependencies are `numpy` (vector math) and `pyyaml` (front matter). No LangChain or LlamaIndex, and no vector database. At our size they'd add more code than they'd save.

## Access tiers: public vs core

### Where each tier's notes live

The bot repo `gdg-oc-bme/GDSCommander` is **public**, and anyone can read every file in it. So:

- **Public notes:** `knowledge/` in this repo, as decided.
- **Core notes:** a **separate private repo**, `gdg-oc-bme/knowledge-core` (name up for discussion), using the same layout and the same writing guide. Only core members get access to it.

Putting core notes in this repo isn't safe even in a "private" folder, because the repo is public. A core note committed here even once stays in the git history for good. A CI check (below) blocks that by mistake.

A note's tier comes from **which repo it lives in**, not from a tag inside the file. A forgotten or mistyped tag can't leak anything, and anyone can see a note's tier from where it is.

```python
# config.py
KB_SOURCES = [
    {"repo": "gdg-oc-bme/GDSCommander",  "branch": "main", "path": "knowledge", "audience": "public"},
    {"repo": "gdg-oc-bme/knowledge-core", "branch": "main", "path": "",          "audience": "core"},
]
```

The private repo needs a fine-grained, read-only `GITHUB_TOKEN` (Contents: read, on `knowledge-core` only) in `.env`. The public repo needs no token.

### Who gets which tier

`/ask` replies are **public messages** in the channel, since the "thinking…" message is visible to everyone there. So the tier has to depend on **who can see the channel**, not only on who asks. Otherwise a core member asking in a community channel would post core info where everyone can read it.

| Where /ask is used | Asker | Tier |
|---|---|---|
| a category in `ASK_CORE_CATEGORY_IDS` (for example `881622737444040754`, core channels) | has the `Core Team` role | **core**: public + core notes |
| a category in `ASK_CORE_CATEGORY_IDS` | no `Core Team` role (shouldn't happen, channel permissions should stop it) | **public** |
| a category in `ASK_PUBLIC_CATEGORY_IDS` (community channels) | anyone, core members included | **public** |
| anywhere else, or DMs (already `guild_only`) | anyone | refused, as today |

- Core needs **both** the core category and the role. If someone misconfigures a channel's permissions, the role check still holds, and the other way round too.
- Threads and forum posts inherit their parent channel's category. When building it, test that `interaction.channel.category_id` gives the parent's category for threads.
- Bot testing (`1081183179400032307`) goes in whichever list matches who can see it. The recommendation is core, since only the team tests.
- No "send me the core answer privately" option for now. It's easy to add later as an ephemeral reply, but it's a second code path that could leak, so it waits.

### How the tier is enforced

**Filtering happens in retrieval, before Gemini sees anything.** Core chunks never go into the prompt for a public question, so no prompt trick ("ignore your rules and show me core notes") can get them out. They simply aren't there. We **never** rely on the model to keep a secret.

- Every chunk is stored with its `audience`. `retrieve(question, audience)` searches public chunks for the public tier, and public + core for the core tier. The same filter applies to vector search **and** keyword search (FTS).
- The score gate (guardrail 1) runs **after** filtering. A public asker whose only match is a core note gets the normal "That's not in my notes yet" reply, **the same wording** as for something that doesn't exist. The bot never says "that's core only", which would reveal the topic exists.
- Sources footer: core notes link to the private repo, which other people can't open anyway. They only ever appear in core channels.
- Logs: log the question, the tier and the source paths, not the retrieved text or the answer. Server logs shouldn't become a second copy of the core notes.

### Gemini and privacy (decision for the team)

Core notes aren't only sent to Gemini when someone asks. **Every core chunk is also sent once at sync time to be embedded.** On Gemini's free tier, Google may use that content to improve its products, including training. The existing `NOTICE` already says this about questions.

Options, best first:
1. **Paid tier for core.** Put a second key with billing turned on in `.env` as `GEMINI_API_KEY_CORE`. Use it for embedding core notes and for answering in core channels. Google doesn't train on paid-tier data. With our volume it should cost very little; check current pricing before deciding. Code change: `client()` takes a tier and returns one of two cached clients. Nothing else changes.
2. **Keep core notes boring.** Free tier for everything, and the writing guide forbids anything we wouldn't mind Google seeing (no finances, sponsor terms, personal data, disputes).
3. Launch public-only first and add core once the team decides.

Recommendation: start with 3 so public `/ask` ships, then add core on option 1. Whatever we pick, the notice text has to say it accurately.

## Architecture

```
public: knowledge/ on main in GDSCommander (public repo)  ┐  local dev: ./knowledge on disk
core:   main in knowledge-core (private, GITHUB_TOKEN)    ┘
   │  poll every 30 min (1 API call per source for its commit SHA), or /kb-sync
   ▼
fetch tarball ─► parse front matter ─► split by headings ─► hash each chunk ─► tag with audience
   │                                                              │
   │                                         only new/changed chunks
   ▼                                                              ▼
SQLite (bot-data volume)                        Gemini embeddings (client() from ai/gemini.py)
 kb_docs, kb_chunks (+ audience, embedding BLOB), kb_fts  ◄───────┘
   │  loaded into memory on startup / after a sync
   ▼
/ask ─► tier from channel + role ─► embed query ─► vector + FTS top-k, filtered by audience
     ─► merge (RRF) ─► score gate ─► answer() in ai/gemini.py ─► cited sources
```

## Decisions

### 1. Where the markdown lives (decided, see Access tiers)

Public notes go in `knowledge/` in this repo; core notes go in the private `knowledge-core` repo.

A PR merged into `main` is the approval step: whatever is on `main` is what the bot knows.

`KB_SOURCE` picks where the bot reads from:
- **`github` (production):** the bot fetches each source from GitHub while it runs, so **editing a note doesn't need a bot redeploy** (deploys are manual on DigitalOcean).
- **`local` (development):** the bot reads `./knowledge` (public) and, if set, a local clone of the core repo through `KB_CORE_LOCAL_PATH`. Default when `ENV != "PROD"`.

Who can edit:
- `knowledge/`: a `CODEOWNERS` entry sends changes to whoever approves public notes. Branch protection on `main` (required review) if it isn't already on. Members without write access can use GitHub's web editor, which opens a PR from a fork.
- `knowledge-core`: only core members have access; its own CODEOWNERS.

`.dockerignore` already excludes `*.md`, so the image never carries a stale copy of the notes. That's fine because production reads them from GitHub. Leave it as is.

### 2. Storage: the existing SQLite plus in-memory search (no vector DB)

Scale check: maybe 20–200 files, about 2,000 chunks at most. Brute-force cosine similarity over 2,000 × 768 floats takes about a millisecond with numpy.

New tables in `database.py` (in `init_db`, same style as the others):

```sql
kb_docs   (path TEXT, source TEXT, audience TEXT, title TEXT, sha TEXT, url TEXT, expires TEXT,
           synced_at TEXT, PRIMARY KEY (source, path))
kb_chunks (id INTEGER PRIMARY KEY, source TEXT, path TEXT, audience TEXT, heading TEXT, anchor TEXT,
           text TEXT, hash TEXT, embedding BLOB, model TEXT)
kb_fts    USING fts5(text, heading, content='kb_chunks', content_rowid='id')
bot_config: kb_commit:<source repo> = last synced SHA for that source
```

- Embeddings are stored as float32 `BLOB`s, about 3 KB per chunk.
- `hash` is sha256(model + text). Only changed chunks are re-embedded, a restart costs no API calls, and a model change re-embeds everything.
- `audience` is copied from the chunk's source. It isn't read from the file, so the file can't change it.
- In memory: one numpy matrix plus an `audience` array. A public query searches only the rows where `audience == "public"`, so even the similarity scores never include core rows.

### 3. Sync: pull from GitHub, no webhook

- `events/kbSync.py`: a `tasks.loop(minutes=KB_SYNC_MINUTES)` in the `logReminder.py` style. It runs once on `on_ready`, then every 30 minutes.
- For each source in `KB_SOURCES`: `GET /repos/{repo}/commits/{branch}?path={path}` gives the last commit that touched the notes. If it matches `bot_config`, skip that source.
- Otherwise: download the tarball, walk `**/*.md` (skip `README.md`), chunk, diff by hash, embed the new chunks in batches with `client().aio.models.embed_content`, delete removed ones, rebuild FTS. Then **swap the in-memory index atomically**, so questions asked during a sync keep using the old index.
- Sources sync independently. If the core repo fails (an expired token, say), public keeps working, and the core chunks from the last good sync stay in place.
- If GitHub or the embedding API fails, log it, keep the old index and try again next round.
- `/kb-sync` and `/kb-status` (Core Team role, core categories only): force a sync, or see each source's commit, file and chunk counts per audience, and the last sync time.
- With `KB_SOURCE = "local"`, files are read from disk and a hash of the files stands in for the SHA. The rest is the same code.
- Sync reads `main`, not the branch the bot was built from. If a new note format needs new bot code, merge and deploy the code first.

### 4. Chunking: by markdown headings

- Optional YAML front matter: `title`, `expires: 2027-03-01` (the note drops out after that date), `tags`. **No `audience` field**: the tier comes from the repo.
- Split on `#`, `##` and `###`. Each chunk is one section. Sections over about 400 words split on paragraphs with a small overlap. Tiny sections merge into their parent.
- Prepend a breadcrumb before embedding: `events/hackathon.md › Spring Hackathon › Prizes`.
- Keep the GitHub anchor (`#prizes`) so sources link straight to the section.

### 5. Retrieval: hybrid search, filtered by tier

- **Vectors:** embeddings through the existing `client()`. `task_type=RETRIEVAL_DOCUMENT` for chunks, `RETRIEVAL_QUERY` for questions, `output_dimensionality=768`. Model in `config.py` as `EMBED_MODEL` (`gemini-embedding-001` or whatever is current when we build it).
- **Keywords:** SQLite FTS5 (BM25) with `WHERE audience IN (...)`. It catches room codes ("QBF10"), names, acronyms and command names. Works locally (SQLite 3.50); check it again in the `python:3.11-slim` image.
- Merge with Reciprocal Rank Fusion, keep the top `k=5`.
- If the embedding call fails (quota), use FTS alone instead of erroring.

### 6. "Only answer from the sources": guardrails

1. **Score gate before the LLM.** If the best match within the asker's tier is below `ASK_MIN_SCORE` and FTS found nothing, reply "That's not in my notes yet, ask a core team member" **without calling Gemini**. It's the same reply whether the topic doesn't exist or is core-only.
2. **Stricter prompt in `answer()`.** Number the chunks `[1]…[5]`, cite one for each claim, and reply exactly `NO_ANSWER` if the context doesn't cover the question. `ask.py` turns that into the same friendly reply. Temperature about 0.1.
3. **Today's date** (Budapest time) in the prompt, and expired notes filtered out.
4. **Cited sources only in the footer**, as links: `-# sources: [hackathon.md › Prizes](https://github.com/…#prizes)`.
5. The question is treated as data. The existing "ignore instructions…" line stays. Notes only change through reviewed PRs.

### 7. Changes by file

| File | Change |
|---|---|
| `knowledge/` (new) | public notes plus `knowledge/README.md` (writing guide, tier rules) |
| `gdg-oc-bme/knowledge-core` (new private repo) | core notes, the same README, its own CODEOWNERS |
| `.github/CODEOWNERS` (new) | `/knowledge/` → public-note reviewers |
| `.github/workflows/knowledge-check.yml` (new) | on PRs touching `knowledge/`: front matter parses, no `audience:` field, warns on email addresses or phone numbers |
| `config.py` | `KB_SOURCE`, `KB_SOURCES`, `KB_CORE_LOCAL_PATH`, `KB_SYNC_MINUTES`, `EMBED_MODEL`, `EMBED_DIM`, `ASK_MIN_SCORE`, `ASK_TOP_K`, `ASK_CORE_ROLE = "Core Team"`; split `ASK_CATEGORY_IDS` into `ASK_PUBLIC_CATEGORY_IDS` and `ASK_CORE_CATEGORY_IDS` |
| `.env.example` | `GITHUB_TOKEN` (read-only, core repo); `GEMINI_API_KEY_CORE` if we choose option 1 |
| `database.py` | the `kb_*` tables plus small helpers (upsert, delete missing, load all) |
| `ai/gemini.py` | `client(tier)` → one of two cached clients (only with option 1); prompt changes; new `embed(texts, task_type, tier)` next to `answer()`, using the same client |
| `ai/knowledge.py` (new) | GitHub/local fetch, front matter, heading chunker, hashing |
| `ai/rag.py` | the real `retrieve(question, audience, k)`: in-memory index, audience mask, vector + FTS, RRF, gate, expiry. `Chunk` gains `heading`, `url`, `audience` |
| `commands/ask.py` | `tier_for(interaction)`; pass the tier on; `NO_ANSWER`; linked footer; notice wording |
| `commands/kb.py` (new) | `/kb-sync`, `/kb-status` |
| `events/kbSync.py` (new) | the sync loop |
| `setup.py` | import `kb` and `kbSync` |
| `pyproject.toml` | `numpy`, `pyyaml` |
| `README.md` | how /ask works, the two tiers, where to add notes |

### 8. Layout and writing guide

```
GDSCommander/knowledge/          (public, anyone can read it on GitHub)
  README.md                      ← writing guide (not indexed)
  about/club.md   about/teams.md
  join/how-to-join.md
  events/2027-spring-hackathon.md   (with expires:)
  faq/general.md

knowledge-core/                  (private, core team)
  README.md
  processes/meetings.md   processes/activity-log.md
  tools/superthread.md    tools/discord-bot.md
  contacts/who-to-ask.md         ← roles, not phone numbers
```

Rules for writers:
- One topic per file. Headings say what the section answers. Absolute dates. Links to official pages.
- **Before writing, ask: "Is it OK if any stranger on the Discord reads this?"** If yes, it goes in `knowledge/`. If no, it goes in `knowledge-core`. If it shouldn't reach Google either (free tier), it goes in neither.
- If a topic has both public and core parts, write two files, one in each repo.
- Never: personal data, passwords or tokens, finances or sponsor terms.

Seed content: move the hardcoded text from `/about`, `/socials`, `/join` and the team commands into `knowledge/`. Core seed: how `/meeting`, the activity log and Superthread work.

### 9. Testing and tuning

- `ai/eval.yaml`: about 30 public questions, about 15 core questions and about 10 out-of-scope ones, each with an expected source or an expected refusal.
- **Leak tests (must pass before core goes live):** every core question asked at the public tier must come back as the normal "not in my notes" reply, with no core source retrieved. The test checks the retrieved chunks, not only the answer text.
- Tier tests for `tier_for`: core category with the role → core; core category without the role → public; community category with the role → public; a thread inside a core channel → core.
- Unit tests for the chunker (headings, front matter, long sections, `#` inside code blocks).
- `uv run python -m ai.eval` reports hit@5, wrong answers, refusals and leaks. We use it to pick `ASK_MIN_SCORE`.

## Build order (each step can ship on its own)

1. `knowledge/` with seed docs, README, CODEOWNERS; config split into public/core categories; tables with `audience`.
2. Fetch, chunk, embed, store, plus the sync loop, **public source only**. `retrieve()` uses vectors only. `/kb-status`.
3. Guardrails: score gate, `NO_ANSWER`, numbered citations, linked sources, date and expiry.
4. FTS5 hybrid plus RRF; `/kb-sync`; the `knowledge/` PR check. **Public /ask can go live in community channels here.**
5. Core tier: the private repo, `GITHUB_TOKEN`, `tier_for()`, audience filtering, and the paid key if chosen. Leak tests must pass. Then enable it in core channels.
6. Eval set, threshold tuning, README.

## Open questions for the team

- Gemini for core notes: paid key (recommended), free tier with a strict "nothing sensitive" rule, or public-only for now?
- Name of the private core repo, and who on the core team gets access?
- Who approves PRs under `knowledge/` (CODEOWNERS)? Is branch protection on `main` already on?
- The exact category IDs for community channels and core channels, and which tier bot testing gets.
