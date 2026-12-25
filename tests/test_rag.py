import asyncio
import re
import zlib
from datetime import date, timedelta

import numpy as np
import pytest

import database
from ai import rag
from config import EMBED_DIM


async def fake_embed(texts, task_type):
    # bag of words in hashed buckets, same words means similar vectors
    matrix = np.zeros((len(texts), EMBED_DIM), dtype=np.float32)
    for row, text in enumerate(texts):
        for word in re.findall(r"\w+", text.lower()):
            if len(word) >= 3:
                matrix[row, zlib.crc32(word.encode()) % EMBED_DIM] += 1
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.where(norms == 0, 1, norms)


async def broken_embed(texts, task_type):
    raise RuntimeError("quota")


@pytest.fixture
def kb(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("KB_SOURCE", "local")
    monkeypatch.setattr(rag, "embed", fake_embed)
    monkeypatch.setattr(rag, "index", rag.Index())
    database.init_db()
    return tmp_path


def test_fts_query_ignores_syntax(kb):
    # none of this may raise or act like fts syntax
    for text in ['"NEAR(" OR *', "a b", "the and for", "' OR 1=1 --", "col:val ^x", '"""', "___ ***", ""]:
        assert isinstance(database.kb_search_fts(text, 5), list)


def test_fts_only_matches_words(kb):
    rows = [("a.md", "Joining", "joining", "u", "Anyone can join the club", "e", None, "h1", None),
            ("a.md", "Other", "other", "u", "Pizza night", "e", None, "h2", None)]
    database.kb_replace(rows, "v1")
    assert [i for i, _ in database.kb_search_fts('who "can" join OR pizza *', 5)]  # words only, OR between them
    assert len(database.kb_search_fts("pizza", 5)) == 1
    assert database.kb_search_fts("NEAR(", 5) == []
    assert database.kb_version() == "v1"


def test_sync_and_retrieve(kb, monkeypatch):
    monkeypatch.setattr(rag, "ASK_MIN_SCORE", 0.3)  # bag of words scores lower than real embeddings (here: 0.38 on topic, 0.26 hungarian pm)
    result = asyncio.run(rag.sync())
    assert result.startswith("synced")
    assert database.kb_version()
    rows = database.kb_load()
    assert rows and all(row["embedding"] is not None for row in rows)

    chunks = asyncio.run(rag.retrieve("Can non-BME students join?"))
    assert chunks
    assert chunks[0].source == "club/overview-and-faq.md"
    assert "non-BME" in chunks[0].heading
    assert chunks[0].score >= 0.3
    assert chunks[0].url.endswith("#can-non-bme-students-join-gdg-on-campus-bme")
    assert len(chunks) <= 5

    # off topic gets nothing, so gemini is never asked
    assert asyncio.run(rag.retrieve("weather forecast for Paris tomorrow")) == []
    assert asyncio.run(rag.retrieve("write me a poem about my cat")) == []
    # one shared word isn't enough while vector search works
    assert asyncio.run(rag.retrieve("Who is the Hungarian prime minister?")) == []


def test_second_sync_does_nothing_and_force_reuses_embeddings(kb, monkeypatch):
    asyncio.run(rag.sync())
    assert asyncio.run(rag.sync()) == "already up to date"
    monkeypatch.setattr(rag, "embed", broken_embed)  # would fail if it tried to embed again
    result = asyncio.run(rag.sync(force=True))
    assert "0 newly embedded" in result


def test_embedding_failure_still_has_keyword_search(kb, monkeypatch):
    monkeypatch.setattr(rag, "embed", broken_embed)
    result = asyncio.run(rag.sync())
    assert "embedding failed" in result
    assert database.kb_version() is None  # so the next sync tries again
    assert all(row["embedding"] is None for row in database.kb_load())
    chunks = asyncio.run(rag.retrieve("Can non-BME students join?"))
    assert chunks and chunks[0].source == "club/overview-and-faq.md"
    assert chunks[0].score == 0
    assert asyncio.run(rag.retrieve("weather forecast for Paris tomorrow")) == []


def test_query_embedding_failure_falls_back_to_keywords(kb, monkeypatch):
    asyncio.run(rag.sync())
    monkeypatch.setattr(rag, "embed", broken_embed)
    chunks = asyncio.run(rag.retrieve("Can non-BME students join?"))
    assert chunks and chunks[0].source == "club/overview-and-faq.md"


def test_expired_notes_are_skipped(kb):
    yesterday = (date.today() - timedelta(days=2)).isoformat()
    rows = [("e.md", "Hackathon", "hackathon", "u", "The hackathon prizes are big", "e", yesterday, "h1", None)]
    database.kb_replace(rows, "v1")
    rag.load_index()
    assert asyncio.run(rag.retrieve("hackathon prizes")) == []
