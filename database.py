import sqlite3
import os
import re

# Docker sets DB_PATH to a mounted volume so the data survives redeploys
DB_PATH = os.getenv("DB_PATH", "gdscommander.db")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # Table to map Discord IDs to Superthread Email/UserIDs
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_mapping (
            discord_id TEXT PRIMARY KEY,
            superthread_email TEXT,
            superthread_user_id TEXT,
            preferred_board_id TEXT
        )
    ''')
    # Table to store bot configuration (Board IDs, etc.)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS bot_config (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')
    # meetings made with /meeting, times are utc
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS meetings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            channel_id TEXT,
            message_id TEXT,
            organizer_id TEXT,
            role_ids TEXT,
            user_ids TEXT,
            starts_at TEXT,
            duration_minutes INTEGER,
            title TEXT,
            description TEXT,
            room TEXT,
            link TEXT,
            status TEXT DEFAULT 'scheduled',
            remind_at TEXT,
            reminded INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    # dbs made before a column existed get it added here
    columns = {row[1] for row in cursor.execute("PRAGMA table_info(meetings)")}
    for column, kind in [("user_ids", "TEXT"), ("remind_at", "TEXT"), ("reminded", "INTEGER DEFAULT 0")]:
        if column not in columns:
            cursor.execute(f"ALTER TABLE meetings ADD COLUMN {column} {kind}")
    # people who've used /ask, so the google notice only shows once
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS ask_users (
            user_id TEXT PRIMARY KEY,
            first_asked_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    # the notes /ask can answer from, embedding is float32 bytes (null if embedding failed)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS kb_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            path TEXT,
            heading TEXT,
            anchor TEXT,
            url TEXT,
            text TEXT,
            embed_text TEXT,
            expires TEXT,
            hash TEXT,
            embedding BLOB
        )
    ''')
    # keyword search over the same chunks, rebuilt after every sync
    cursor.execute("CREATE VIRTUAL TABLE IF NOT EXISTS kb_fts USING fts5(heading, text, chunk_id UNINDEXED, tokenize='porter unicode61')")
    conn.commit()
    conn.close()

def save_user_mapping(discord_id, email, user_id=None, board_id=None):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT OR REPLACE INTO user_mapping (discord_id, superthread_email, superthread_user_id, preferred_board_id)
        VALUES (?, ?, ?, ?)
    ''', (str(discord_id), email, user_id, board_id))
    conn.commit()
    conn.close()

def get_superthread_id(discord_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT superthread_user_id FROM user_mapping WHERE discord_id = ?', (str(discord_id),))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None

def get_user_config(discord_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT superthread_email, superthread_user_id, preferred_board_id FROM user_mapping WHERE discord_id = ?', (str(discord_id),))
    row = cursor.fetchone()
    conn.close()
    if row:
        return {"email": row[0], "user_id": row[1], "board_id": row[2]}
    return None

def get_discord_id_from_superthread(superthread_user_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('SELECT discord_id FROM user_mapping WHERE superthread_user_id = ?', (superthread_user_id,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None

def save_meeting(guild_id, channel_id, message_id, organizer_id, role_ids, user_ids, starts_at, duration_minutes, title, description, room, link, remind_at):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO meetings (guild_id, channel_id, message_id, organizer_id, role_ids, user_ids, starts_at, duration_minutes, title, description, room, link, remind_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (str(guild_id), str(channel_id), str(message_id), str(organizer_id), ",".join(map(str, role_ids)), ",".join(map(str, user_ids)),
          starts_at, duration_minutes, title, description, room, link, remind_at))
    conn.commit()
    conn.close()

def due_reminders(now):
    # reminders whose time came, for meetings that haven't started yet
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, guild_id, channel_id, message_id, role_ids, user_ids, starts_at, title FROM meetings
        WHERE status = 'scheduled' AND reminded = 0 AND remind_at <= ? AND starts_at > ?
    ''', (now, now))
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rows

def mark_reminded(meeting_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('UPDATE meetings SET reminded = 1 WHERE id = ?', (meeting_id,))
    conn.commit()
    conn.close()

def first_ask(user_id):
    # true only the very first time someone uses /ask
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('INSERT OR IGNORE INTO ask_users (user_id) VALUES (?)', (str(user_id),))
    first = cursor.rowcount == 1
    conn.commit()
    conn.close()
    return first

KB_COLUMNS = "id, path, heading, anchor, url, text, embed_text, expires, hash, embedding"
STOPWORDS = {"the", "and", "for", "are", "but", "not", "you", "can", "how", "what", "who", "when", "where", "why", "does",
             "did", "has", "have", "had", "was", "were", "will", "with", "about", "from", "that", "this", "there", "their",
             "they", "them", "its", "our", "your", "any", "all", "get", "got", "tell", "please", "would", "could", "should"}

def kb_embeddings_by_hash():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT hash, embedding FROM kb_chunks WHERE embedding IS NOT NULL").fetchall()
    conn.close()
    return dict(rows)

def kb_replace(chunks_rows, version):
    # swaps the whole index in one transaction, rows are (path, heading, anchor, url, text, embed_text, expires, hash, embedding)
    # version None means the embedding failed, so the next sync tries again
    conn = sqlite3.connect(DB_PATH)
    with conn:
        conn.execute("DELETE FROM kb_chunks")
        conn.execute("DELETE FROM kb_fts")
        conn.executemany(
            "INSERT INTO kb_chunks (path, heading, anchor, url, text, embed_text, expires, hash, embedding) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            chunks_rows)
        conn.execute("INSERT INTO kb_fts (heading, text, chunk_id) SELECT heading, text, id FROM kb_chunks")
        if version is not None:
            conn.execute("INSERT OR REPLACE INTO bot_config (key, value) VALUES ('kb_version', ?)", (version,))
    conn.close()

def kb_load():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(f"SELECT {KB_COLUMNS} FROM kb_chunks ORDER BY id").fetchall()
    conn.close()
    return rows

def kb_version():
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT value FROM bot_config WHERE key = 'kb_version'").fetchone()
    conn.close()
    return row[0] if row else None

def kb_search_fts(query_terms, limit):
    # query_terms is the question, only words get through so nobody can write fts syntax
    words = [word for word in re.findall(r"\w+", query_terms.lower()) if len(word) >= 3 and word not in STOPWORDS]
    if not words:
        return []
    match = " OR ".join('"' + word + '"' for word in dict.fromkeys(words))
    conn = sqlite3.connect(DB_PATH)
    try:
        # bm25 is lower for better matches
        return conn.execute("SELECT chunk_id, bm25(kb_fts) FROM kb_fts WHERE kb_fts MATCH ? ORDER BY bm25(kb_fts) LIMIT ?",
                            (match, limit)).fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()

def list_user_mappings():
    """Returns all current mappings for validation logs."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT discord_id, superthread_email, superthread_user_id, preferred_board_id FROM user_mapping")
    rows = cursor.fetchall()
    conn.close()
    return rows

if __name__ == "__main__":
    init_db()
    print("Database initialized.")
