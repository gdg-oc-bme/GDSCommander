'''reads the markdown notes in knowledge/ and cuts them into pieces for /ask'''
import asyncio
import hashlib
import io
import logging
import re
import tarfile
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import aiohttp
import yaml

from config import KB_REPO, KB_PATH, kb_branch

logger = logging.getLogger("GDSCommander.knowledge")

MAX_WORDS = 400  # longer sections get split
MIN_WORDS = 30  # shorter ones get merged into the section under them
MAX_FILE_BYTES = 1_000_000  # nobody writes a 1 MB note, skip it if they do
GITHUB_API = "https://api.github.com"
TIMEOUT = aiohttp.ClientTimeout(total=30)

HEADING = re.compile(r"^ {0,3}(#{1,3})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


@dataclass
class Piece:
    path: str  # relative to knowledge/, e.g. "club/overview-and-faq.md"
    heading: str  # "H1 › H2 › H3", empty for text before the first heading
    anchor: str  # github's #anchor for the heading, empty if there's none
    text: str  # the section as markdown
    embed_text: str  # what gets embedded, the breadcrumb plus the text
    expires: date | None
    title: str


def skip(path):
    return path.name.lower() == "readme.md"  # the writing guide, not a note


def load_local(path):
    # (version, {relpath: text}), version changes whenever any note changes
    folder = Path(path)
    if not folder.is_absolute():
        folder = Path(__file__).resolve().parent.parent / folder
    files = {}
    for file in sorted(folder.rglob("*.md")):
        if file.is_file() and not skip(file):
            files[file.relative_to(folder).as_posix()] = file.read_text(encoding="utf-8")
    digest = hashlib.sha256()
    for relpath, text in sorted(files.items()):
        digest.update(f"{relpath}\0{text}\0".encode())
    return digest.hexdigest(), files


async def load_github(repo, branch, path, token=None):
    # (commit sha, {relpath: text}), raises if github can't be reached
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "GDSCommander-bot"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    path = path.strip("/")
    async with aiohttp.ClientSession(headers=headers, timeout=TIMEOUT) as session:
        # the list endpoint, the single commit one ignores ?path=
        async with session.get(f"{GITHUB_API}/repos/{repo}/commits", params={"sha": branch, "path": path, "per_page": 1}) as response:
            response.raise_for_status()
            commits = await response.json()
        if not commits:
            return None, {}  # the folder isn't on that branch (yet), nothing to sync
        sha = commits[0]["sha"]
        async with session.get(f"{GITHUB_API}/repos/{repo}/tarball/{sha}") as response:
            response.raise_for_status()
            data = await response.read()
    return sha, await asyncio.to_thread(read_tarball, data, path)


def read_tarball(data, path):
    files = {}
    prefix = f"{path}/" if path else ""
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member in tar.getmembers():
            # every name starts with a "owner-repo-sha/" folder
            _, _, inner = member.name.partition("/")
            if not member.isfile() or not inner.startswith(prefix) or not inner.endswith(".md"):
                continue
            relpath = inner[len(prefix):]
            if skip(Path(relpath)) or member.size > MAX_FILE_BYTES:
                continue
            files[relpath] = tar.extractfile(member).read().decode("utf-8")
    return files


def url_for(relpath, anchor=""):
    base = f"https://github.com/{KB_REPO}/blob/{kb_branch()}/{KB_PATH}/{relpath}"
    return f"{base}#{anchor}" if anchor else base


def plain(heading):
    # what github shows for a heading: no emphasis, no backslash escapes, link text only
    heading = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    heading = re.sub(r"\\(.)", r"\1", heading)
    for mark in ("**", "__", "*", "`"):
        heading = heading.replace(mark, "")
    return heading.strip()


def slug(heading):
    # github's anchor: lowercase, keep letters/digits/spaces/-/_, spaces become hyphens
    kept = "".join(
        char for char in plain(heading).lower()
        if char in " -_" or unicodedata.category(char)[0] in "LNM"
    )
    return kept.replace(" ", "-")


def front_matter(text):
    # (meta, rest), a broken front matter is skipped but still cut off so it doesn't end up in the notes
    match = re.match(r"\A---[ \t]*\r?\n(.*?\r?\n)?---[ \t]*(?:\r?\n|\Z)", text, re.S)
    if not match:
        return {}, text
    try:
        meta = yaml.safe_load(match.group(1) or "")
    except yaml.YAMLError:
        logger.warning("Front matter isn't valid yaml, ignoring it")
        meta = None
    return (meta if isinstance(meta, dict) else {}), text[match.end():]


def to_date(value):
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        return None


def sections(body):
    # [{level, title, raw, lines}], headings inside code fences don't count
    found = [{"level": 0, "title": "", "raw": "", "lines": []}]
    fence = None
    for line in body.splitlines():
        match = FENCE.match(line)
        if match:
            if fence is None:
                fence = match.group(1)
            elif match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence):
                fence = None
        heading = HEADING.match(line) if fence is None and not match else None
        if heading:
            found.append({"level": len(heading.group(1)), "title": plain(heading.group(2)), "raw": heading.group(2), "lines": []})
        else:
            found[-1]["lines"].append(line)
    return found


def words(text):
    return len(text.split())


def paragraphs(text):
    # split on blank lines, but never inside a code fence
    result, current, fence = [], [], None
    for line in text.splitlines():
        match = FENCE.match(line)
        if match:
            if fence is None:
                fence = match.group(1)
            elif match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence):
                fence = None
        if not line.strip() and fence is None:
            if current:
                result.append("\n".join(current))
                current = []
        else:
            current.append(line)
    if current:
        result.append("\n".join(current))
    return result


def split_long(text):
    # about MAX_WORDS per part, each part starts with the last paragraph of the one before
    if words(text) <= MAX_WORDS:
        return [text]
    parts, current, count = [], [], 0
    for paragraph in paragraphs(text):
        size = words(paragraph)
        if current and count + size > MAX_WORDS:
            parts.append("\n\n".join(current))
            last = current[-1]
            current = [last] if words(last) <= MAX_WORDS // 2 else []
            count = words(last) if current else 0
        current.append(paragraph)
        count += size
    parts.append("\n\n".join(current))
    return parts


def parse(relpath, text):
    meta, body = front_matter(text)
    expires = to_date(meta.get("expires")) if meta.get("expires") else None
    found = sections(body)

    # breadcrumb and anchor for each section
    stack, seen, items = [], {}, []
    for section in found:
        if section["level"]:
            while stack and stack[-1][0] >= section["level"]:
                stack.pop()
            stack.append((section["level"], section["title"]))
            base = slug(section["raw"])
            anchor, number = base, 0
            while anchor in seen:  # same heading twice in a file, github adds -1, -2
                number += 1
                anchor = f"{base}-{number}"
            seen[anchor] = True
        else:
            anchor = ""
        items.append({
            "level": section["level"],
            "heading": " › ".join(title for _, title in stack) if section["level"] else "",
            "anchor": anchor,
            "mark": "#" * section["level"] + " " + section["raw"] if section["level"] else "",
            "text": "\n".join(section["lines"]).strip(),
        })

    # a tiny section goes into the section under it, so it isn't a useless chunk of its own
    # (empty ones are dropped, but they still end the section before them)
    merged = []
    for item in items:
        last = merged[-1] if merged else None
        if last and not last.get("closed") and item["level"] <= last["level"]:
            last["closed"] = True
        if not item["text"]:
            continue
        if last and not last.get("closed") and words(last["text"]) < MIN_WORDS and last["level"] and item["level"] > last["level"]:
            last["text"] += f"\n\n{item['mark']}\n\n{item['text']}"
        else:
            merged.append(item)

    title = meta.get("title") or next((i["heading"].split(" › ")[0] for i in items if i["heading"]), Path(relpath).stem)
    pieces = []
    for item in merged:
        crumb = " › ".join(part for part in (relpath, item["heading"]) if part)
        for part in split_long(item["text"]):
            pieces.append(Piece(relpath, item["heading"], item["anchor"], part, f"{crumb}\n\n{part}", expires, str(title)))
    return pieces
