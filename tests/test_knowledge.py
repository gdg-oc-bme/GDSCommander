from datetime import date
from pathlib import Path

from ai.knowledge import load_local, parse, slug, words

FENCE = "`" * 3


def test_slug_examples():
    assert slug("**Is GDG on Campus BME officially affiliated with Google?**") == "is-gdg-on-campus-bme-officially-affiliated-with-google"
    assert slug(r"**1\. Tech Team Engineering Overview**") == "1-tech-team-engineering-overview"
    assert slug("2.1 The `bot` & more_stuff") == "21-the-bot--more_stuff"
    assert slug("Éves találkozó") == "éves-találkozó"


def test_duplicate_slugs():
    pieces = parse("a.md", "# A\n\n## Same\n\nfirst\n\n## Same\n\nsecond\n\n## Same\n\nthird\n")
    assert [p.anchor for p in pieces if p.heading.endswith("Same")] == ["same", "same-1", "same-2"]


def test_front_matter():
    text = "---\ntitle: Hackathon\nexpires: 2027-03-01\ntags: [events]\n---\n# Prizes\n\nwords here\n"
    pieces = parse("events/h.md", text)
    assert len(pieces) == 1
    assert pieces[0].title == "Hackathon"
    assert pieces[0].expires == date(2027, 3, 1)
    assert "title:" not in pieces[0].text


def test_broken_front_matter_is_ignored():
    pieces = parse("a.md", "---\ntitle: [oops\n---\n# Hi\n\nsome text\n")
    assert pieces[0].expires is None
    assert "oops" not in pieces[0].text


def test_hash_in_code_fence_is_not_a_heading():
    text = f"# Setup\n\nrun this:\n\n{FENCE}bash\n# not a heading\n## also not\n{FENCE}\n\nthen go on\n"
    pieces = parse("a.md", text)
    assert len(pieces) == 1
    assert "# not a heading" in pieces[0].text


def test_long_section_splits_with_overlap():
    paragraphs = [f"paragraph {n} " + "word " * 100 for n in range(10)]
    pieces = parse("a.md", "# Long\n\n" + "\n\n".join(paragraphs))
    assert len(pieces) > 1
    assert all(words(p.text) <= 520 for p in pieces)
    assert all(p.anchor == "long" for p in pieces)
    # each part starts with the last paragraph of the one before
    first_last = pieces[0].text.split("\n\n")[-1]
    assert pieces[1].text.startswith(first_last)


def test_split_never_cuts_a_code_fence():
    code = "\n".join(f"line {n}" for n in range(30))
    blocks = [f"{FENCE}\n{code}\n\n{code}\n{FENCE}" if n == 3 else "word " * 150 for n in range(6)]
    pieces = parse("a.md", "# Long\n\n" + "\n\n".join(blocks))
    for piece in pieces:
        assert piece.text.count(FENCE) % 2 == 0


def test_breadcrumb_and_embed_text():
    pieces = parse("faq/x.md", "# FAQ\n\n## Joining\n\n### Who can join?\n\n" + "anyone at all " * 12)
    piece = pieces[0]
    assert piece.heading == "FAQ › Joining › Who can join?"
    assert piece.embed_text.startswith("faq/x.md › FAQ › Joining › Who can join?\n\n")


def test_tiny_section_merges_into_child_only():
    text = "# Top\n\nshort intro\n\n## Child\n\n" + "body " * 40 + "\n\n## Sibling\n\n" + "other " * 40
    pieces = parse("a.md", text)
    assert len(pieces) == 2
    assert "short intro" in pieces[0].text and "## Child" in pieces[0].text
    # a tiny section followed by a sibling stays as it is
    pieces = parse("a.md", "# A\n\ntiny\n\n# B\n\n" + "body " * 40)
    assert len(pieces) == 2


def test_empty_sections_dropped():
    pieces = parse("a.md", "# A\n\n## B\n\n" + "body " * 40)
    assert [p.heading for p in pieces] == ["A › B"]


def test_real_files_parse():
    folder = Path(__file__).resolve().parent.parent / "knowledge"
    version, files = load_local(folder)
    assert version
    assert set(files) == {"club/overview-and-faq.md", "tech/projects.md"}  # README.md is skipped
    for relpath, text in files.items():
        pieces = parse(relpath, text)
        assert 10 <= len(pieces) <= 60
        assert all(p.anchor for p in pieces)
        assert all(p.text.strip() for p in pieces)
    faq = {p.anchor for p in parse("club/overview-and-faq.md", files["club/overview-and-faq.md"])}
    assert "is-gdg-on-campus-bme-officially-affiliated-with-google" in faq
    tech = {p.anchor for p in parse("tech/projects.md", files["tech/projects.md"])}
    assert "1-tech-team-engineering-overview" in tech
