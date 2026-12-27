'''checks what /ask finds for the questions in eval.yaml, run it with: uv run python -m ai.eval
it needs GEMINI_API_KEY (for the embeddings) and uses a throwaway database, not the bot's'''
import asyncio
import os
import sys
import tempfile
from pathlib import Path

import yaml
from dotenv import load_dotenv

import database
from ai import rag
from ai.gemini import embed
from config import ASK_MIN_SCORE, ASK_TOP_K


async def best_cosine(question):
    # the best similarity before the gate, so you can see where ASK_MIN_SCORE should go
    if not len(rag.index.rows):
        return 0.0
    query = (await embed([question], "RETRIEVAL_QUERY"))[0]
    return float((rag.index.matrix @ query).max())


async def main():
    load_dotenv()
    if not os.getenv("GEMINI_API_KEY"):
        sys.exit("No GEMINI_API_KEY, put one in .env first (aistudio.google.com).")
    os.environ["KB_SOURCE"] = "local"
    database.DB_PATH = str(Path(tempfile.mkdtemp()) / "eval.db")
    database.init_db()
    print(await rag.sync(force=True))

    questions = yaml.safe_load((Path(__file__).parent / "eval.yaml").read_text(encoding="utf-8"))["questions"]
    hits = asked = refused = leaks = off_topic = 0
    print(f"\n{'top':>5}  {'result':<8} question")
    for item in questions:
        question, expect = item["q"], item["expect"]
        top = await best_cosine(question)
        chunks = await rag.retrieve(question)
        sources = [chunk.source for chunk in chunks]
        if expect:
            asked += 1
            ok = expect in sources
            hits += ok
            result = "hit" if ok else ("refused" if not chunks else "MISS")
            refused += not chunks
        else:
            off_topic += 1
            ok = not chunks
            leaks += not ok
            result = "ok" if ok else "FOUND"
        print(f"{top:5.2f}  {result:<8} {question}")
    print(f"\nhit@{ASK_TOP_K}: {hits}/{asked}   wrongly refused: {refused}   off-topic let through: {leaks}/{off_topic}")
    print(f"ASK_MIN_SCORE is {ASK_MIN_SCORE}: it should sit above the 'top' of the off-topic questions and below the real ones")


if __name__ == "__main__":
    asyncio.run(main())
