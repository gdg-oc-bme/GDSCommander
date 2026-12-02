from ai.rag import Chunk
from commands.ask import UNKNOWN, clean_answer, cited_numbers, sources_footer


def chunks():
    return [Chunk(f"text {n}", f"club/file{n}.md", 0.8, f"FAQ › Question {n}", f"https://example.com/{n}") for n in (1, 2, 3)]


def test_citations_single_and_grouped():
    assert cited_numbers("Yes [2]. Also this [1, 3].") == [2, 1, 3]


def test_clean_answer_strips_markers():
    assert clean_answer("Anyone can join [1]. Core needs BME [2, 3].") == "Anyone can join. Core needs BME."


def test_clean_answer_sentinel():
    assert clean_answer("NO_ANSWER") is None
    assert clean_answer("Sorry! NO_ANSWER") is None
    long = "Anyone can come to the events, whatever university they go to, no application needed [1]."
    assert clean_answer(long + " NO_ANSWER") == long.replace(" [1]", "")


def test_footer_lists_only_cited_in_order():
    footer = sources_footer("a [3] b [1] c [3]", chunks(), 2000)
    assert footer.index("file3.md") < footer.index("file1.md")
    assert "file2.md" not in footer
    assert "(<https://example.com/3>)" in footer  # angle brackets so discord doesn't unfurl


def test_footer_falls_back_to_all_and_fits():
    assert all(f"file{n}.md" in sources_footer("no citations", chunks(), 2000) for n in (1, 2, 3))
    small = sources_footer("x [1] [2] [3]", chunks(), 120)
    assert len(small) <= 120 and "file1.md" in small and "file3.md" not in small


def test_unknown_mentions_core_team():
    assert "core team" in UNKNOWN
