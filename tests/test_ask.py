import asyncio

from ai.rag import Chunk
from commands import ask
from commands.ask import UNKNOWN, clean_answer


def chunks():
    return [Chunk(f"text {n}", f"club/file{n}.md", 0.8, f"FAQ › Question {n}", f"https://example.com/{n}") for n in (1, 2)]


def test_clean_answer_strips_markers():
    assert clean_answer("Anyone can join [1]. Core needs BME [2, 3].") == "Anyone can join. Core needs BME."


def test_clean_answer_sentinel():
    assert clean_answer("NO_ANSWER") is None
    assert clean_answer("Sorry! NO_ANSWER") is None
    long = "Anyone can come to the events, whatever university they go to, no application needed [1]."
    assert clean_answer(long + " NO_ANSWER") == long.replace(" [1]", "")


def test_unknown_mentions_core_team():
    assert "core team" in UNKNOWN


def test_reply_has_no_sources(monkeypatch):
    async def fake_retrieve(question):
        return chunks()

    async def fake_answer(question, found):
        return "Anyone can join [1]."

    monkeypatch.setattr(ask, "retrieve", fake_retrieve)
    monkeypatch.setattr(ask, "answer", fake_answer)
    reply = asyncio.run(ask.build_reply("question"))
    assert reply == "> question\nAnyone can join."
    assert "sources" not in reply and "http" not in reply


def test_nothing_retrieved_is_unknown_without_asking_gemini(monkeypatch):
    async def fake_retrieve(question):
        return []

    async def fake_answer(question, found):
        raise AssertionError("answer shouldn't be called")

    monkeypatch.setattr(ask, "retrieve", fake_retrieve)
    monkeypatch.setattr(ask, "answer", fake_answer)
    assert asyncio.run(ask.build_reply("question")) == "> question\n" + UNKNOWN
