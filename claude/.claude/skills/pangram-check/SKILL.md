---
name: pangram-check
description: Check a piece of writing for AI authorship with the Pangram detector and report review statistics plus the passages flagged as AI-generated or AI-assisted. Use this whenever I ask whether a text "reads as AI", want an "AI check", "AI detection", "Pangram", "GPTZero-style" check, or want to know which paragraphs of a draft, student paper, referee report, or abstract look machine-written, even if I do not name Pangram. Works best on the rendered PDF or DOCX and can check one section ("section 3", "the conclusion") or a page range; also takes .qmd/.tex/.md sources, the editor selection, pasted text, and stdin. Detection only, never rewriting.
argument-hint: "<paper.pdf|paper.docx|file> [--section 3|\"Conclusion\"] [--pages 4-6] [--annotated]"
---

# Pangram AI-writing check

Run my Pangram subscription against a text and give me a reviewer-style report: overall verdict, share of AI-generated / AI-assisted / human text, and the exact passages that were flagged, so I can see at a glance which parts a reader (or a journal's screening tool) would question. You report, you do not rewrite.

## The script does the work

`~/.claude/skills/pangram-check/scripts/pangram_check.py` (standard library only, already executable) extracts the prose, submits it, polls for the result, and renders the report. Call it with `python3`, which is pre-allowed, so there is no permission prompt:

```bash
python3 ~/.claude/skills/pangram-check/scripts/pangram_check.py paper.pdf --section 3 \
  --save-json <SCRATCHPAD>/pangram_raw.json \
  --out <SCRATCHPAD>/pangram_report.md
```

Selecting what to send:

- `--section X` takes a section number (`3`, `3.2`, `A.1`), an exact title (`"Research Design"`), or a title prefix (`"Conclusion"`). It keeps the subsections and stops at the next heading of the same level. Works for PDF (via the bookmark outline, falling back to heading detection), DOCX, .tex, .qmd and .md.
- `--pages 4-6` or `--pages 2,5-7` for PDFs, counted as page positions in the file, not printed folios.
- `--dry-run` prints the exact text that would be sent, unbilled and without needing the key. Use it when the request names a section or pages and you are not certain the selector will land, or when the pages hold figures or tables; then send the real call.
- Given a `.qmd`, `.tex` or `.md`, the script swaps in a rendered `.pdf` or `.docx` with the same name from the same folder, and says so (and warns if it is older than the source). Pass `--as-is` to send the source itself.

What the extraction removes so that the detector sees only running prose: for PDFs, page numbers, running headers, footnotes, captions, figure labels, table cells and equations (by font size and geometry, with mupdf; poppler's pdftotext is the fallback); for DOCX and sources, headings, code chunks, inline code, citations, raw TeX, math, images and tables.

Other flags: `--format annotated` (full text with `⟦AI 0.97⟧...⟦/AI⟧` markers around flagged spans), `--format json`, `--from-json RAW` (re-render a saved response without calling the API), `--model X` and `--list-models`, `--dashboard` (public Pangram link; the text becomes viewable at that link, so only when I ask), `--raw` (send a file verbatim), `--min-words 0` (override the short-text guard), `--max-words N` (quote length per flagged passage). Exit code 4 means the input could not be extracted; the message lists the sections the document has. Read `references/pangram-api.md` only if the API itself misbehaves.

## Handling the API key

The key lives in the macOS Keychain (service `pangram-api-key`), or `PANGRAM_API_KEY`, or `~/.config/pangram/api_key`. The script reads it internally and never prints it. Your side of that contract:

- Never run `security find-generic-password`, `cat ~/.config/pangram/api_key`, `echo $PANGRAM_API_KEY`, or anything else that would put the key into the transcript. The transcript is logged, so a key that appears there is a key that leaked.
- If the script exits with code 2 ("No Pangram API key found"), relay its setup instructions to me verbatim and stop. I will store the key myself in my own terminal. Do not ask me to paste the key into the chat, and do not offer to store it for me.
- Do not add the key to any file in the dotfiles repo, settings, or memory.

## Workflow

1. **Pick the input.** Prefer what a reader sees: the rendered PDF or DOCX of the manuscript. Sources (.qmd, .tex) carry chunks, comments and macros, and the script already prefers a rendered sibling when one exists. In order of precedence: a path in `$ARGUMENTS`; the editor selection; text pasted in the message; `-` for stdin. For a selection or pasted text, write it to `<SCRATCHPAD>/pangram_input.txt` first and pass that path (keeps long text off the command line).
2. **Narrow to what I asked about.** "Check section 3", "the conclusion", "pages 12 to 14" map to `--section` and `--pages`. If I ask about the whole paper, send the whole file. Do not send the appendix, references or supplementary material unless I ask; `--section` on the top-level sections, one call each, is the usual shape for a full review of a long paper.
3. **Run once per text.** Always pass `--save-json` so the raw response is kept in the scratchpad; every resubmission is billed (about $0.50 per 1,000 words), so re-render from the saved JSON (`--from-json`) when I ask for a different view, a longer excerpt, or the annotated text. The stderr line "Sending N words from ..." names the section and pages that were actually used; if that is not what I asked for, stop and say so rather than sending again blindly.
4. **Report in chat** using the structure below. The script's markdown is the raw material, not the final answer: lead with the verdict, keep the table, quote the flagged passages, then add two to four sentences of interpretation.
5. **Stop there.** If I then ask to revise flagged passages, that is ordinary editing work on my prose under my style rules, and I decide what to change. Do not propose rewrites unprompted, and do not describe the task as "evading" or "beating" the detector.

## Report structure

```
**Verdict: <Mixed | AI | Human>** (<headline>)

| Statistic | Value |
|---|---|
| Text checked | paper.pdf, section 3 Research Design, pages 13 to 21 |
| Words analysed | ... |
| AI-generated | NN% (k segments) |
| AI-assisted | NN% (k segments) |
| Human | NN% (k segments) |
| Highest AI score | 0.xx |

**Flagged passages** (in text order)
1. AI, score 0.97, High confidence, 148 words
   > first ~60 words of the passage [...] last words
2. AI-assisted, score 0.55, Medium confidence, 90 words
   > ...

**Reading.** Two to four sentences: which parts of the document carry the flags (introduction, lit review, methods), whether the flags are clustered or scattered, whether any "Human" segment sits close to the boundary (score ≥ 0.3), and the main caveat that applies (short text, markup stripped, non-English, heavy quotation, boilerplate such as a methods paragraph).
```

Where the saved files are (`pangram_raw.json`, `pangram_report.md`, both full absolute paths) goes in one line at the end.

## Interpreting Pangram sensibly

- The window `label` is the authoritative call. In Pangram 4.1 the `ai_assistance_score` saturates at 0 or 1 for nearly every window, so it does not grade severity; the strength of a call lives in `confidence` (High/Medium/Low) and `calibrated_confidence` (0 to 1), which the script prints per passage. Treat a Low-confidence flag (calibrated below about 0.85) as "worth a look", a High-confidence one (above 0.99) as a firm flag. The script's final section lists Human-labelled windows whose call is weak; mention them as borderline, not as flags.
- Windows are short (roughly a sentence to a paragraph, 15 to 100 words), so flags often land on single sentences. Say whether they cluster in one passage or scatter across the text.
- `prediction_short` is `Mixed` whenever both human and AI windows exist. Say which parts are which rather than repeating "mixed".
- `is_humanized` / `humanizer_score` (Pangram 4) flag text that looks like it was run through a paraphrasing or "humanizer" tool. Mention it only when set.
- Detectors are least reliable on texts under about 50 words, on heavily formulaic prose (methods boilerplate, legal text, lists of definitions), on non-English text, and on text with lots of quotation. State the applicable caveat once; do not pad the report with generic disclaimers.
- Window offsets refer to the text Pangram returns (it may normalise whitespace), not to line numbers in the source file. Locate passages by quoting them, not by line.

## Privacy

Only the text I point at is sent to Pangram. Never send data files, other documents from the same folder, or anything from directories covered by my data-privacy rules. Do not use `--dashboard` unless I ask for a shareable link.
