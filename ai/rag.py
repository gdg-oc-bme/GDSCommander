'''finds what /ask should know for a question: the notes in knowledge/, searched by meaning and by keywords'''
import asyncio
import hashlib
import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from os import getenv
from zoneinfo import ZoneInfo

import numpy as np

import database
from ai.gemini import embed
from ai.knowledge import load_github, load_local, parse, url_for
from config import (ASK_MIN_SCORE, ASK_TOP_K, EMBED_DIM, EMBED_MODEL, KB_PATH, KB_REPO,
                    MEETING_TIMEZONE, kb_branch, kb_source)

logger = logging.getLogger("GDSCommander.rag")

CANDIDATES = 20  # how many each search hands to the merge
RRF_K = 60  # the usual constant for reciprocal rank fusion


@dataclass
class Chunk:
    text: str
    source: str  # where it came from, shown under the answer, e.g. "club/overview-and-faq.md"
    score: float = 1.0  # cosine similarity to the question, higher is better, 0 if there was no vector search
    heading: str = ""  # "H1 › H2", the section it's from
    url: str = ""  # link to the section on github


@dataclass
class Index:
    chunks: list = field(default_factory=list)  # (id, Chunk, expires) for every chunk, embedded or not
    rows: list = field(default_factory=list)  # which chunk each row of the matrix is
    matrix: np.ndarray = field(default_factory=lambda: np.zeros((0, EMBED_DIM), dtype=np.float32))


index = Index()  # swapped as a whole, so a question during a sync never sees half an index
lock = asyncio.Lock()
last_sync = {"at": None, "result": "not synced yet"}  # for /kb-status


def load_index():
    # builds the in-memory index from what's stored in the database
    global index
    chunks, rows, vectors = [], [], []
    for row in database.kb_load():
        expires = date.fromisoformat(row["expires"]) if row["expires"] else None
        chunks.append((row["id"], Chunk(row["text"], row["path"], 0.0, row["heading"], row["url"]), expires))
        if row["embedding"] is not None:
            rows.append(len(chunks) - 1)
            vectors.append(np.frombuffer(row["embedding"], dtype=np.float32))
    matrix = np.stack(vectors) if vectors else np.zeros((0, EMBED_DIM), dtype=np.float32)
    index = Index(chunks, rows, matrix)
    return len(chunks)


def chunk_hash(embed_text):
    # a different model or size makes new hashes, so everything gets embedded again
    return hashlib.sha256(f"{EMBED_MODEL}{EMBED_DIM}{embed_text}".encode()).hexdigest()


async def sync(force=False):
    # returns a short status for /kb-sync, never raises, on any problem the old index stays
    if lock.locked():
        return "a sync is already running"
    async with lock:
        try:
            result = await do_sync(force)
        except Exception as error:
            logger.exception("Knowledge sync failed, keeping the old index")
            result = f"failed, kept the old notes ({type(error).__name__}: {error})"
        last_sync["at"] = datetime.now(ZoneInfo(MEETING_TIMEZONE))
        last_sync["result"] = result
        return result


async def do_sync(force):
    if kb_source() == "github":
        version, files = await load_github(KB_REPO, kb_branch(), KB_PATH, getenv("GITHUB_TOKEN"))
    else:
        version, files = load_local(KB_PATH)
    if version is None:
        return f"no {KB_PATH}/ folder on {kb_branch()} yet, kept the old notes"
    if version == database.kb_version() and not force:
        return "already up to date"

    pieces = [piece for relpath, text in sorted(files.items()) for piece in parse(relpath, text)]
    hashes = [chunk_hash(piece.embed_text) for piece in pieces]
    known = database.kb_embeddings_by_hash()
    missing = {hash: piece.embed_text for hash, piece in zip(hashes, pieces) if hash not in known}
    failed = False
    if missing:
        try:
            vectors = await embed(list(missing.values()), "RETRIEVAL_DOCUMENT")
            known.update({hash: vector.tobytes() for hash, vector in zip(missing, vectors)})
        except Exception:
            # keyword search still works without them, and not saving the version means the next sync tries again
            logger.exception("Couldn't embed the notes")
            failed = True
    rows = [
        (piece.path, piece.heading, piece.anchor, url_for(piece.path, piece.anchor), piece.text, piece.embed_text,
         piece.expires.isoformat() if piece.expires else None, hash, known.get(hash))
        for piece, hash in zip(pieces, hashes)
    ]
    database.kb_replace(rows, None if failed else version)
    load_index()
    if failed:
        return f"synced {len(rows)} chunks, but embedding failed so it's keywords only until the next sync"
    return f"synced {len(rows)} chunks from {len(files)} files ({len(missing)} newly embedded)"


async def retrieve(question: str, k: int = ASK_TOP_K) -> list[Chunk]:
    current = index  # one look, it can get swapped while we work
    today = datetime.now(ZoneInfo(MEETING_TIMEZONE)).date()
    alive = [not (expires and expires < today) for _, _, expires in current.chunks]

    # by meaning
    score = {}  # chunk position -> cosine similarity
    vector_ranking = []
    if len(current.rows):
        try:
            query = (await embed([question], "RETRIEVAL_QUERY"))[0]
            similarity = current.matrix @ query
            score = {current.rows[n]: float(similarity[n]) for n in range(len(current.rows))}
            vector_ranking = sorted((i for i in score if alive[i]), key=score.get, reverse=True)[:CANDIDATES]
        except Exception:
            logger.exception("Couldn't embed the question, using keyword search only")
            score = {}

    # by keywords
    position = {chunk_id: i for i, (chunk_id, _, _) in enumerate(current.chunks)}
    keyword_ranking = [position[chunk_id] for chunk_id, _ in database.kb_search_fts(question, CANDIDATES)
                       if chunk_id in position and alive[position[chunk_id]]]

    # nothing close enough means nothing to say, so gemini doesn't get to guess.
    # keywords only decide this when the question couldn't be embedded: one shared word
    # ("hungarian", "team") would let almost any off-topic question through
    if vector_ranking or score:
        if not vector_ranking or score[vector_ranking[0]] < ASK_MIN_SCORE:
            return []
    elif not keyword_ranking:
        return []

    # reciprocal rank fusion
    fused = {}
    for ranking in (vector_ranking, keyword_ranking):
        for rank, i in enumerate(ranking):
            fused[i] = fused.get(i, 0) + 1 / (RRF_K + rank + 1)

    best = sorted(fused, key=fused.get, reverse=True)[:k]
    result = []
    for i in best:
        chunk = current.chunks[i][1]
        result.append(Chunk(chunk.text, chunk.source, score.get(i, 0.0), chunk.heading, chunk.url))
    return result
