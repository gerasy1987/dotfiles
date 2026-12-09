#!/usr/bin/env python3
"""Check text for AI authorship with the Pangram API and print a review report.

Dependency-free (standard library only). The API key is read from, in order:
  1. environment variable PANGRAM_API_KEY (explicit override)
  2. macOS Keychain generic password with service "pangram-api-key"
     (store once with: security add-generic-password -a "$USER" -s pangram-api-key -w)
  3. Linux secret service (secret-tool) with the same service name
  4. file ~/.config/pangram/api_key (mode 600, single line)
The key is never printed, logged, or written anywhere by this script.
Set PANGRAM_API_BASE to point at a mock server for testing.

Usage:
  pangram_check.py FILE [--format md|annotated|json] [--out REPORT.md] [--save-json RAW.json]
  pangram_check.py --text "..." ...
  cat file.txt | pangram_check.py - ...
  pangram_check.py --from-json RAW.json [--format ...]   # re-render without a new API call
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API_BASE = os.environ.get("PANGRAM_API_BASE", "https://text.external-api.pangram.com")
KEYCHAIN_SERVICE = "pangram-api-key"
KEY_FILE = Path.home() / ".config" / "pangram" / "api_key"
POLL_INTERVAL = 0.5
HTTP_TIMEOUT = 15
DEFAULT_TIMEOUT = 300
MARKUP_SUFFIXES = {".tex", ".md", ".qmd", ".rmd", ".docx", ".rtf", ".html", ".odt"}
LABEL_AI = "AI-Generated"
LABEL_ASSISTED = "AI-Assisted"
LABEL_HUMAN = "Human Written"


# --------------------------------------------------------------------------- key


class KeyNotFound(Exception):
    pass


def _keychain_lookup() -> str | None:
    if sys.platform != "darwin" or shutil.which("security") is None:
        return None
    proc = subprocess.run(
        ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return None
    key = proc.stdout.strip()
    return key or None


def _secret_tool_lookup() -> str | None:
    if shutil.which("secret-tool") is None:
        return None
    proc = subprocess.run(
        ["secret-tool", "lookup", "service", KEYCHAIN_SERVICE],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return None
    key = proc.stdout.strip()
    return key or None


def _file_lookup() -> str | None:
    try:
        if not KEY_FILE.is_file():
            return None
        mode = KEY_FILE.stat().st_mode & 0o777
        if mode & 0o077:
            sys.stderr.write(
                f"warning: {KEY_FILE} is readable by others (mode {mode:o}); run chmod 600 on it.\n"
            )
        key = KEY_FILE.read_text(encoding="utf-8").strip()
        return key or None
    except OSError:
        return None


def load_api_key() -> str:
    key = os.environ.get("PANGRAM_API_KEY", "").strip()
    if key:
        return key
    for lookup in (_keychain_lookup, _secret_tool_lookup, _file_lookup):
        key = lookup()
        if key:
            return key
    if key:
        return key
    raise KeyNotFound(
        "No Pangram API key found.\n"
        "Store it once, in your own terminal (not through Claude), with:\n"
        f'  security add-generic-password -a "$USER" -s {KEYCHAIN_SERVICE} -w\n'
        "The -w flag with no value prompts for the key and hides what you type.\n"
        "On Linux use: secret-tool store --label='Pangram API key' service "
        f"{KEYCHAIN_SERVICE}\n"
        f"or set PANGRAM_API_KEY, or write the key to {KEY_FILE} with chmod 600."
    )


# --------------------------------------------------------------------------- api


class ApiError(Exception):
    pass


def _request(method: str, url: str, api_key: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("x-api-key", api_key)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            payload = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        hints = {
            401: "the API key was rejected (check the Keychain entry).",
            402: "payment required: the Pangram subscription or credits need attention.",
            403: "the requested model is not enabled for this API key.",
            422: "the input text or model selector was rejected.",
            429: "rate limit exceeded; wait and retry.",
        }
        hint = hints.get(exc.code, "")
        raise ApiError(f"HTTP {exc.code} from {method} {url.split('?')[0]}: {hint} {detail}".strip())
    except urllib.error.URLError as exc:
        raise ApiError(f"network error contacting Pangram: {exc.reason}")
    try:
        parsed = json.loads(payload)
    except json.JSONDecodeError:
        raise ApiError(f"non-JSON response from Pangram: {payload[:300]}")
    if isinstance(parsed, dict) and "error" in parsed:
        raise ApiError(f"Pangram error: {parsed['error']}")
    if not isinstance(parsed, dict):
        raise ApiError(f"unexpected response shape: {payload[:300]}")
    return parsed


def list_models(api_key: str) -> list[str]:
    resp = _request("GET", f"{API_BASE}/models", api_key)
    models = resp.get("models")
    if not isinstance(models, list):
        raise ApiError(f"unexpected /models response: {resp}")
    return [m for m in models if isinstance(m, str)]


def predict(text: str, api_key: str, model: str, dashboard: bool, timeout: float) -> dict:
    body = {"text": text, "model": model, "public_dashboard_link": dashboard}
    created = _request("POST", f"{API_BASE}/task", api_key, body)
    task_id = created.get("task_id")
    if not isinstance(task_id, str) or not task_id:
        raise ApiError(f"no task_id in response: {created}")
    deadline = time.monotonic() + timeout
    while True:
        if time.monotonic() >= deadline:
            raise ApiError(f"task {task_id} did not finish within {timeout:.0f}s")
        result = _request("GET", f"{API_BASE}/task/{task_id}", api_key)
        stage = result.get("stage")
        if stage == "STAGE_SUCCESS":
            return result
        if stage == "STAGE_FAILED":
            msg = result.get("headline") or result.get("detail") or "task failed"
            raise ApiError(f"Pangram could not analyse the text: {msg}")
        if stage is None:
            raise ApiError(f"missing stage in task result: {result}")
        time.sleep(POLL_INTERVAL)


# --------------------------------------------------------------------------- input

PANDOC_FORMATS = {".md": "markdown", ".qmd": "markdown", ".rmd": "markdown", ".tex": "latex",
                  ".html": "html", ".docx": "docx", ".rtf": "rtf", ".odt": "odt"}
SOURCE_SUFFIXES = {".qmd", ".rmd", ".tex", ".md"}
SHORTCODE_RE = re.compile(r"\{\{<.*?>\}\}", re.S)
# Quarto/RMarkdown executable chunks (```{r} ... ```), which pandoc does not treat as code
CHUNK_RE = re.compile(r"^(`{3,}|~{3,})\{[^\n]*\}[^\n]*\n.*?^\1[ \t]*$", re.M | re.S)
HEADING_NUM_RE = re.compile(r"^(\d+(?:\.\d+)*|[A-Z](?:\.\d+)*)\.?\s+(?=\S)")
HERE = Path(__file__).resolve().parent
STRIP_FILTER = HERE / "strip_markup.lua"
SECTION_FILTER = HERE / "section.lua"


class InputError(Exception):
    pass


def _squeeze(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _split_heading(title: str) -> tuple[str | None, str]:
    """'3.2 Intervention' -> ('3.2', 'intervention'); 'References' -> (None, 'references')."""
    title = _squeeze(title)
    m = HEADING_NUM_RE.match(title)
    if m:
        return m.group(1), title[m.end():].lower()
    return None, title.lower()


def _heading_score(query: str, title: str) -> int:
    q = _squeeze(query).lower().rstrip(".")
    num, name = _split_heading(title)
    if num and num.lower() == q:
        return 3
    if name == q or _squeeze(title).lower() == q:
        return 2
    if name.startswith(q) and (len(name) == len(q) or not name[len(q)].isalnum()):
        return 1
    return 0


def _heading_level(title: str, fallback: int = 1) -> int:
    num, _ = _split_heading(title)
    return num.count(".") + 1 if num else fallback


def _join_lines(lines: list[str]) -> str:
    out = ""
    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        if out.endswith("-") and ln[:1].islower():
            out = out[:-1] + ln
        elif out:
            out += " " + ln
        else:
            out = ln
    return out


# ---- pandoc-based inputs (docx, tex, md, qmd, ...)


def _pandoc_plain(path: Path, suffix: str, section: str | None) -> str:
    """Convert a markup file to running prose: no code chunks, citations, raw TeX, or math."""
    fmt = PANDOC_FORMATS.get(suffix)
    cmd = ["pandoc", "-t", "plain", "--wrap=none"]
    env = dict(os.environ)
    if section:
        if not SECTION_FILTER.is_file():
            raise InputError(f"missing {SECTION_FILTER}")
        env["PANGRAM_SECTION"] = section
        cmd += ["--lua-filter", str(SECTION_FILTER)]
    if STRIP_FILTER.is_file():
        cmd += ["--lua-filter", str(STRIP_FILTER)]
    if fmt == "markdown":
        # Feed markdown via stdin so Quarto chunks and shortcodes can be removed first.
        text = path.read_text(encoding="utf-8", errors="replace")
        text = SHORTCODE_RE.sub("", CHUNK_RE.sub("", text))
        proc = subprocess.run(cmd + ["-f", fmt], input=text, capture_output=True, text=True, env=env)
    else:
        if fmt:
            cmd += ["-f", fmt]
        proc = subprocess.run(cmd + [str(path)], capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        msg = proc.stderr.strip()
        if "section not found" in msg:
            msg = msg[msg.index("section not found"):]
            msg = msg.split("\nstack traceback")[0]
        raise InputError(f"pandoc failed on {path.name}: {msg}")
    out = proc.stdout
    if not out.strip():
        raise InputError(f"pandoc produced no text from {path.name}")
    # tidy what removed citations and code leave behind: "update ." -> "update."
    out = re.sub(r"[ \t ]+([.,;:?!)\]])", r"\1", out)
    out = re.sub(r"\(\s*\)", "", out)
    return re.sub(r"\n{3,}", "\n\n", out)


# ---- PDF inputs


def _pdf_page_count(path: Path) -> int | None:
    if shutil.which("qpdf"):
        proc = subprocess.run(["qpdf", "--show-npages", str(path)], capture_output=True, text=True)
        if proc.returncode == 0 and proc.stdout.strip().isdigit():
            return int(proc.stdout.strip())
    if shutil.which("pdfinfo"):
        proc = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True)
        m = re.search(r"^Pages:\s+(\d+)", proc.stdout, re.M)
        if m:
            return int(m.group(1))
    return None


def _pdf_outline(path: Path) -> list[dict]:
    """Flattened bookmarks: [{title, page, level}] in document order (needs qpdf)."""
    if not shutil.which("qpdf"):
        return []
    proc = subprocess.run(["qpdf", "--json", "--json-key=outlines", str(path)], capture_output=True, text=True)
    if proc.returncode != 0:
        return []
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return []

    def walk(items, level):
        for it in items or []:
            page = it.get("destpageposfrom1")
            if isinstance(page, int):
                yield {"title": _squeeze(it.get("title", "")), "page": page, "level": level}
            yield from walk(it.get("kids"), level + 1)

    return list(walk(data.get("outlines"), 1))


def _pdf_lines_mutool(path: Path, pagespec: str | None) -> list[dict]:
    """Text lines with geometry and font size via mupdf structured text."""
    import tempfile
    import xml.etree.ElementTree as ET

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "stext.xml"
        cmd = ["mutool", "draw", "-q", "-F", "stext", "-o", str(out), str(path)]
        if pagespec:
            cmd.append(pagespec)
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0 or not out.is_file():
            raise InputError(f"mutool failed: {proc.stderr.strip()[:200]}")
        root = ET.parse(out).getroot()
    lines: list[dict] = []
    for pno, page in enumerate(root.iter("page")):
        for bno, block in enumerate(page.iter("block")):
            for line in block.iter("line"):
                text = line.get("text")
                if text is None:
                    text = "".join(ch.get("c", "") for ch in line.iter("char"))
                text = _squeeze(text)
                if not text:
                    continue
                sizes: list[float] = []
                for font in line.iter("font"):
                    n = sum(1 for _ in font.iter("char")) or 1
                    try:
                        sizes.extend([float(font.get("size", "0"))] * n)
                    except ValueError:
                        pass
                sizes.sort()
                try:
                    x0, y0, x1, y1 = (float(v) for v in line.get("bbox", "0 0 0 0").split())
                except ValueError:
                    x0 = y0 = x1 = y1 = 0.0
                lines.append({"text": text, "size": sizes[len(sizes) // 2] if sizes else 0.0,
                              "x0": x0, "y0": y0, "x1": x1, "y1": y1, "page": pno, "block": bno})
    return lines


def _mode(values, step: float) -> float:
    hist: dict[float, int] = {}
    for v in values:
        key = round(v / step) * step
        hist[key] = hist.get(key, 0) + 1
    return max(hist, key=hist.get) if hist else 0.0


def _lines_to_blocks(lines: list[dict]) -> list[dict]:
    """Group body lines into paragraphs; headings and small text become their own blocks.

    Manuscripts are often double spaced, so mupdf emits one block per line. Paragraph
    boundaries are recovered from the line pitch, first-line indentation, and the ragged
    right edge of a paragraph's last line.
    """
    hist: dict[float, int] = {}
    for ln in lines:
        key = round(ln["size"] * 2) / 2
        hist[key] = hist.get(key, 0) + len(ln["text"])
    body = max(hist, key=hist.get) if hist else 0.0
    out: list[dict] = []
    pages: dict[int, list[dict]] = {}
    for ln in lines:
        pages.setdefault(ln["page"], []).append(ln)
    for _, plines in sorted(pages.items()):
        body_lines = [ln for ln in plines if abs(ln["size"] - body) <= 1.0]
        widths = [ln["x1"] - ln["x0"] for ln in body_lines]
        maxw = max(widths) if widths else 0.0
        wide = [ln for ln in body_lines if ln["x1"] - ln["x0"] >= 0.4 * maxw]
        starts: dict[float, int] = {}
        for ln in wide:
            key = round(ln["x0"] / 5) * 5
            starts[key] = starts.get(key, 0) + 1
        col_starts = [x for x, c in starts.items() if c >= 3] or ([min(ln["x0"] for ln in body_lines)] if body_lines else [])
        right = {cs: _mode([ln["x1"] for ln in wide if abs(ln["x0"] - cs) <= 10], 5) or
                 max([ln["x1"] for ln in wide if abs(ln["x0"] - cs) <= 10] or [cs]) for cs in col_starts}
        deltas = sorted(b["y0"] - a["y0"] for a, b in zip(body_lines, body_lines[1:]) if b["y0"] > a["y0"])
        pitch = deltas[len(deltas) // 2] if deltas else 14.0
        cur: list[dict] = []
        prev: dict | None = None
        prev_cs: float | None = None

        def flush() -> None:
            if cur:
                out.append({"text": _join_lines([l["text"] for l in cur]), "size": body})
                cur.clear()

        for ln in plines:
            if body and ln["size"] >= body + 1.5:
                flush()
                key = (ln["page"], ln["block"])
                if out and out[-1].get("hblock") == key:
                    out[-1]["text"] += " " + ln["text"]
                else:
                    out.append({"text": ln["text"], "size": ln["size"], "hblock": key})
                prev = None
                continue
            if body and ln["size"] < body - 1.0:
                flush()
                out.append({"text": ln["text"], "size": ln["size"]})
                prev = None
                continue
            cs = min(col_starts, key=lambda c: abs(ln["x0"] - c)) if col_starts else None
            if cs is None or ln["x0"] < cs - 10 or ln["x0"] > cs + 30:
                flush()
                out.append({"text": ln["text"], "size": ln["size"], "fragment": True})
                prev = None
                continue
            new_para = not cur
            if cur and prev is not None:
                gap = ln["y0"] - prev["y0"]
                width = max(1.0, right.get(prev_cs or cs, cs) - (prev_cs or cs))
                ragged = prev["x1"] < right.get(prev_cs or cs, cs) - 0.06 * width
                if gap < 0 or gap > 1.6 * pitch or ln["x0"] > cs + 8 or ragged or cs != prev_cs:
                    new_para = True
            if new_para:
                flush()
            cur.append(ln)
            prev, prev_cs = ln, cs
        flush()
    # Re-attach paragraph tails split by a page break, a footnote or a page number:
    # a paragraph that starts lowercase, or follows one with no sentence-final
    # punctuation, continues the previous paragraph. Furniture in between is skipped.
    merged: list[dict] = []
    last_plain: int | None = None
    terminal = ".?!\"\u201d)"

    def is_plain(b: dict) -> bool:
        return "hblock" not in b and not b.get("fragment") and b["size"] == body

    def is_furniture(b: dict) -> bool:
        return b["size"] < body - 1.0 or bool(b.get("fragment")) or b["text"].isdigit()

    for b in out:
        if is_plain(b) and last_plain is not None:
            prev_text = merged[last_plain]["text"]
            gap_ok = all(is_furniture(x) for x in merged[last_plain + 1:])
            continues = b["text"][:1].islower() or prev_text[-1:] not in terminal
            if gap_ok and continues:
                merged[last_plain]["text"] = _join_lines([prev_text, b["text"]])
                continue
        merged.append(b)
        if is_plain(b):
            last_plain = len(merged) - 1
        elif "hblock" in b:
            last_plain = None  # a heading ends any paragraph
    return merged


def _pdf_blocks_pdftotext(path: Path, pagespec: str | None) -> list[dict]:
    """Fallback without font sizes: reflow pdftotext output using line-length heuristics."""
    ranges = [r.strip() for r in (pagespec or "").split(",") if r.strip()] or [None]
    chunks = []
    for r in ranges:
        cmd = ["pdftotext"]
        if r:
            a, _, b = r.partition("-")
            cmd += ["-f", a, "-l", b or a]
        proc = subprocess.run(cmd + [str(path), "-"], capture_output=True, text=True)
        if proc.returncode != 0:
            raise InputError(f"pdftotext failed: {proc.stderr.strip()[:200]}")
        chunks.append(proc.stdout)
    blocks: list[dict] = []
    for page in "\f".join(chunks).split("\f"):
        lines = [ln.rstrip() for ln in page.split("\n")]
        lengths = sorted(len(ln) for ln in lines if ln.strip())
        median = lengths[len(lengths) // 2] if lengths else 80
        para: list[str] = []
        for ln in lines:
            if not ln.strip():
                if para:
                    blocks.append({"text": _join_lines(para), "size": 0.0})
                    para = []
                continue
            para.append(ln)
            short = len(ln) < 0.7 * median
            if short and (ln.rstrip()[-1:] in '.?!:"”)' or len(ln.split()) <= 12):
                blocks.append({"text": _join_lines(para), "size": 0.0})
                para = []
        if para:
            blocks.append({"text": _join_lines(para), "size": 0.0})
    return blocks


def _classify_blocks(blocks: list[dict]) -> list[dict]:
    """Mark headings, drop page furniture, footnotes, captions, table cells and equations."""
    sized = [b for b in blocks if b["size"] > 0]
    body = 0.0
    if sized:
        hist: dict[float, int] = {}
        for b in sized:
            key = round(b["size"] * 2) / 2
            hist[key] = hist.get(key, 0) + len(b["text"])
        body = max(hist, key=hist.get)
    counts: dict[str, int] = {}
    for b in blocks:
        counts[b["text"]] = counts.get(b["text"], 0) + 1
    kept: list[dict] = []
    for b in blocks:
        text = b["text"]
        words = text.split()
        letters = sum(ch.isalpha() for ch in text)
        if not words or re.fullmatch(r"[\divxlc]+", text.lower()):
            continue  # page numbers
        if counts[text] >= 3 and len(words) <= 12:
            continue  # running headers and footers
        is_heading = False
        if body and b["size"] >= body + 1.5 and len(words) <= 16:
            is_heading = True
        elif HEADING_NUM_RE.match(text) and len(words) <= 14 and text[-1] not in ".?!,;":
            is_heading = True
        if is_heading:
            kept.append({"text": text, "heading": True})
            continue
        if body and b["size"] < body - 1.0:
            continue  # footnotes, captions, figure text
        if re.match(r"^(Figure|Fig\.|Table|Tab\.|Note|Notes|Source)s?\s*[A-Z]?\d*[.:]", text):
            continue  # captions and table notes
        if letters < 0.6 * max(1, len(text.replace(" ", ""))):
            continue  # tables, equations, numeric rows
        if len(words) <= 8 and text[-1] not in ".?!”\")":
            continue  # table cells, stray labels
        if len(words) <= 12 and not re.search(r"[.?!]", text):
            continue  # figure labels, timeline boxes, bullet fragments
        kept.append({"text": text, "heading": False})
    return kept


def _pdf_text(path: Path, pages: str | None, section: str | None) -> tuple[str, str]:
    """Return (prose, description) for a PDF, optionally restricted to pages or a section."""
    if shutil.which("mutool"):
        def extractor(p: Path, spec: str | None) -> list[dict]:
            return _lines_to_blocks(_pdf_lines_mutool(p, spec))
    elif shutil.which("pdftotext"):
        extractor = _pdf_blocks_pdftotext
    else:
        raise InputError("neither mutool (mupdf) nor pdftotext (poppler) is installed")
    pagespec = pages.replace(" ", "") if pages else None
    desc = path.name
    target = nxt = None
    if section:
        outline = _pdf_outline(path)
        scored = [(_heading_score(section, e["title"]), i) for i, e in enumerate(outline)]
        scored = [(s, i) for s, i in scored if s > 0]
        if scored:
            best = max(scored)[1]
            target = outline[best]
            nxt = next((e for e in outline[best + 1:] if e["level"] <= target["level"]), None)
            last = nxt["page"] if nxt else (_pdf_page_count(path) or target["page"] + 30)
            pagespec = f"{target['page']}-{last}"
    blocks = _classify_blocks(extractor(path, pagespec))
    if section:
        if target is None:
            headings = [b["text"] for b in blocks if b["heading"]]
            scored = [(_heading_score(section, h), i) for i, h in enumerate(headings)]
            scored = [(s, i) for s, i in scored if s > 0]
            if not scored:
                if outline:
                    listing = "\n".join("  " * e["level"] + e["title"] for e in outline[:80])
                else:
                    listing = "\n".join(f"  {h}" for h in headings[:60]) or "  (none detected)"
                raise InputError(f"section not found: {section}\nsections in {path.name}:\n{listing}")
            target = {"title": headings[max(scored)[1]], "level": _heading_level(headings[max(scored)[1]])}
            level = target["level"]
            nxt = next((
                {"title": h} for h in headings[headings.index(target["title"]) + 1:]
                if _heading_level(h) <= level
            ), None)
        # trim to the heading and the one that follows it
        start_i = next((i for i, b in enumerate(blocks) if b["heading"] and _heading_score(target["title"], b["text"]) >= 2
                        or b["heading"] and _split_heading(b["text"])[1] == _split_heading(target["title"])[1]), 0)
        end_i = len(blocks)
        if nxt:
            end_i = next((i for i, b in enumerate(blocks) if i > start_i and b["heading"]
                          and _split_heading(b["text"])[1] == _split_heading(nxt["title"])[1]), len(blocks))
        blocks = blocks[start_i:end_i]
        desc += f", section “{target['title']}”"
        if pagespec:
            desc += f" (pages {pagespec})"
    elif pagespec:
        desc += f", pages {pagespec}"
    prose = "\n\n".join(b["text"] for b in blocks if not b["heading"])
    if not prose.strip():
        raise InputError(f"no prose extracted from {desc}")
    return prose, desc


# ---- dispatcher


def _rendered_sibling(path: Path) -> Path | None:
    cands = [path.with_suffix(ext) for ext in (".pdf", ".docx")]
    cands = [c for c in cands if c.is_file()]
    return max(cands, key=lambda c: c.stat().st_mtime) if cands else None


def read_input(args: argparse.Namespace) -> tuple[str, str]:
    """Return (text, source_description)."""
    if args.text is not None:
        return args.text, "inline text"
    if args.path == "-":
        return sys.stdin.read(), "stdin"
    path = Path(args.path).expanduser()
    if not path.is_file():
        raise InputError(f"no such file: {path}")
    suffix = path.suffix.lower()
    if suffix in SOURCE_SUFFIXES and not args.as_is:
        sib = _rendered_sibling(path)
        if sib:
            note = f"using rendered {sib.name} instead of {path.name} (pass --as-is to send the source)"
            if sib.stat().st_mtime < path.stat().st_mtime:
                note += "; note that it is OLDER than the source"
            sys.stderr.write(note + "\n")
            path, suffix = sib, sib.suffix.lower()
    if suffix == ".pdf":
        return _pdf_text(path, args.pages, args.section)
    if args.pages:
        sys.stderr.write("warning: --pages only applies to PDF input; ignored.\n")
    if not args.raw and suffix in MARKUP_SUFFIXES and shutil.which("pandoc"):
        return _pandoc_plain(path, suffix, args.section), f"{path} (markup stripped with pandoc)"
    if args.section:
        raise InputError("--section needs a PDF, DOCX, or markup file (and pandoc)")
    return path.read_text(encoding="utf-8", errors="replace"), str(path)


# --------------------------------------------------------------------------- report


def _seg(n) -> str:
    try:
        n = int(n)
    except (TypeError, ValueError):
        return f"{n} segments"
    return f"{n} segment" if n == 1 else f"{n} segments"


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.0f}%"


def _score(w: dict) -> float:
    try:
        return float(w.get("ai_assistance_score", 0.0))
    except (TypeError, ValueError):
        return 0.0


def _is_borderline(w: dict) -> bool:
    if _score(w) >= 0.3:
        return True
    if str(w.get("confidence", "")).lower() == "low":
        return True
    calib = w.get("calibrated_confidence")
    return isinstance(calib, (int, float)) and calib < 0.8


def _excerpt(text: str, max_words: int) -> str:
    words = text.split()
    if len(words) <= max_words:
        return " ".join(words)
    head = " ".join(words[: max_words // 2])
    tail = " ".join(words[-(max_words // 2) :])
    return f"{head} [...] {tail}"


def _flagged(windows: list[dict]) -> list[dict]:
    return [w for w in windows if w.get("label") in (LABEL_AI, LABEL_ASSISTED)]


def render_markdown(result: dict, source: str, model: str, max_words: int) -> str:
    windows = result.get("windows") or []
    flagged = _flagged(windows)
    total_words = sum(int(w.get("word_count") or 0) for w in windows) or len(
        (result.get("text") or "").split()
    )
    lines: list[str] = []
    verdict = result.get("prediction_short") or result.get("headline") or "n/a"
    lines.append(f"# Pangram check: {verdict}")
    lines.append("")
    if result.get("headline") or result.get("prediction"):
        lines.append(f"**{result.get('headline', '')}**" if result.get("headline") else "")
        if result.get("prediction"):
            lines.append(result["prediction"])
        lines.append("")
    lines.append("| Statistic | Value |")
    lines.append("|---|---|")
    lines.append(f"| Source | {source} |")
    lines.append(f"| Words analysed | {total_words} |")
    lines.append(f"| Segments | {len(windows)} |")
    lines.append(f"| AI-generated share | {_pct(result.get('fraction_ai'))} ({_seg(result.get('num_ai_segments', 0))}) |")
    lines.append(f"| AI-assisted share | {_pct(result.get('fraction_ai_assisted'))} ({_seg(result.get('num_ai_assisted_segments', 0))}) |")
    lines.append(f"| Human share | {_pct(result.get('fraction_human'))} ({_seg(result.get('num_human_segments', 0))}) |")
    humanized = [w for w in windows if w.get("is_humanized")]
    if any("is_humanized" in w for w in windows):
        lines.append(f"| Humanizer flagged | {_seg(len(humanized))} |")
    if flagged:
        top = max(_score(w) for w in flagged)
        lines.append(f"| Highest AI score | {top:.2f} |")
    lines.append(f"| Model / version | {model} / {result.get('version', 'n/a')} |")
    if result.get("dashboard_link"):
        lines.append(f"| Dashboard | {result['dashboard_link']} |")
    lines.append("")

    if not flagged:
        lines.append("No segment was flagged as AI-generated or AI-assisted.")
        lines.append("")
    else:
        lines.append(f"## Flagged passages ({len(flagged)} of {len(windows)} segments)")
        lines.append("")
        lines.append("Ordered as they appear in the text. Score is Pangram's AI-assistance score (0 = no AI, 1 = fully AI).")
        lines.append("")
        for n, w in enumerate(flagged, 1):
            label = w.get("label", "?")
            tag = "AI" if label == LABEL_AI else "AI-assisted"
            extra = ""
            if w.get("calibrated_confidence") is not None:
                try:
                    extra += f", calibrated {float(w['calibrated_confidence']):.3f}"
                except (TypeError, ValueError):
                    pass
            if w.get("is_humanized"):
                extra += f", humanized ({float(w.get('humanizer_score') or 0):.2f})"
            lines.append(
                f"{n}. **{tag}** score {_score(w):.2f}, {w.get('confidence', '?')} confidence, "
                f"{w.get('word_count', '?')} words, chars {w.get('start_index', '?')}–{w.get('end_index', '?')}{extra}"
            )
            lines.append("")
            lines.append(f"   > {_excerpt(w.get('text', ''), max_words)}")
            lines.append("")

    # Pangram 4.1's ai_assistance_score saturates near 0 or 1; the uncertainty lives in
    # `confidence` and `calibrated_confidence`, so borderline means a shaky Human call.
    low = [w for w in windows if w.get("label") == LABEL_HUMAN and _is_borderline(w)]
    if low:
        lines.append("## Human-labelled segments where the call is weak")
        lines.append("")
        for w in low:
            calib = w.get("calibrated_confidence")
            calib_s = f", calibrated {float(calib):.2f}" if isinstance(calib, (int, float)) else ""
            lines.append(
                f"- {w.get('confidence', '?')} confidence{calib_s}, {w.get('word_count', '?')} words: "
                f"{_excerpt(w.get('text', ''), 24)}"
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_annotated(result: dict) -> str:
    """Full analysed text with flagged windows wrapped in inline markers."""
    text = result.get("text") or ""
    windows = sorted(result.get("windows") or [], key=lambda w: int(w.get("start_index") or 0))
    out: list[str] = []
    cursor = 0
    for w in windows:
        s, e = int(w.get("start_index") or 0), int(w.get("end_index") or 0)
        if s < cursor or e > len(text) or e < s:
            continue
        out.append(text[cursor:s])
        label = w.get("label")
        if label in (LABEL_AI, LABEL_ASSISTED):
            tag = "AI" if label == LABEL_AI else "AI-ASSISTED"
            out.append(f"⟦{tag} {_score(w):.2f}⟧{text[s:e]}⟦/{tag}⟧")
        else:
            out.append(text[s:e])
        cursor = e
    out.append(text[cursor:])
    return "".join(out).rstrip() + "\n"


# --------------------------------------------------------------------------- main


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("path", nargs="?", help="file to check, or - for stdin")
    p.add_argument("--text", help="check this literal text instead of a file")
    p.add_argument("--from-json", metavar="RAW", help="re-render a saved raw response instead of calling the API")
    p.add_argument("--format", choices=["md", "annotated", "json"], default="md")
    p.add_argument("--out", help="write the report here as well as to stdout")
    p.add_argument("--save-json", metavar="RAW", help="save the raw API response (lets you re-render without re-billing)")
    p.add_argument("--model", default="default", help="model selector (see --list-models); default: default")
    p.add_argument("--list-models", action="store_true", help="print the model selectors enabled for your key and exit")
    p.add_argument("--dashboard", action="store_true", help="ask Pangram for a public dashboard link (the text becomes viewable at that link)")
    p.add_argument("--raw", action="store_true", help="send file contents verbatim; do not strip LaTeX/Markdown with pandoc")
    p.add_argument("--section", metavar="NAME_OR_NUMBER", help='only this section, e.g. "Research Design", 3, 3.2, "A.1" (PDF, DOCX, tex, qmd, md)')
    p.add_argument("--pages", metavar="RANGE", help="PDF only: pages to check, e.g. 4-6 or 2,5-7 (printed page positions, 1-based)")
    p.add_argument("--as-is", action="store_true", help="send the .qmd/.tex/.md source even if a rendered .pdf/.docx sits next to it")
    p.add_argument("--dry-run", action="store_true", help="print the text that would be sent and exit; no key needed, nothing billed")
    p.add_argument("--max-words", type=int, default=60, help="words quoted per flagged passage in the md report")
    p.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    p.add_argument("--min-words", type=int, default=50, help="refuse to send texts shorter than this (detector is unreliable on tiny inputs)")
    args = p.parse_args()

    source = "saved response"
    model = args.model
    if args.from_json:
        result = json.loads(Path(args.from_json).read_text(encoding="utf-8"))
        if isinstance(result, dict) and "_meta" in result:
            source = result["_meta"].get("source", source)
            model = result["_meta"].get("model", model)
    else:
        text = ""
        if not args.list_models:
            if args.path is None and args.text is None:
                p.error("give a file path, - for stdin, or --text")
            try:
                text, source = read_input(args)
            except InputError as exc:
                sys.stderr.write(f"error: {exc}\n")
                return 4
            n_words = len(text.split())
            if args.dry_run:
                sys.stderr.write(f"Would send {n_words} words from {source}.\n")
                sys.stdout.write(text if text.endswith("\n") else text + "\n")
                return 0
            if n_words < args.min_words:
                sys.stderr.write(
                    f"error: only {n_words} words; Pangram is unreliable below ~{args.min_words}. "
                    "Pass --min-words 0 to send anyway.\n"
                )
                return 3
        try:
            api_key = load_api_key()
        except KeyNotFound as exc:
            sys.stderr.write(f"error: {exc}\n")
            return 2
        try:
            if args.list_models:
                print("\n".join(list_models(api_key)))
                return 0
            sys.stderr.write(f"Sending {n_words} words from {source} to Pangram ({model})...\n")
            result = predict(text, api_key, model, args.dashboard, args.timeout)
        except ApiError as exc:
            sys.stderr.write(f"error: {exc}\n")
            return 1
        finally:
            api_key = None  # noqa: F841  (drop the reference as soon as possible)
        result["_meta"] = {"source": source, "model": model, "checked_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        if args.save_json:
            Path(args.save_json).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.format == "json":
        report = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    elif args.format == "annotated":
        report = render_annotated(result)
    else:
        report = render_markdown(result, source, model, args.max_words)

    sys.stdout.write(report)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
        sys.stderr.write(f"Report written to {args.out}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
