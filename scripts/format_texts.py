#!/usr/bin/env python3
"""Rewrite the editions of Nāgārjuna as readable Markdown: python3 scripts/format_texts.py

Files still in the as-printed layout (front matter "plain: true") are converted in place; converted
files are left as they are. Verse keeps its lines (two trailing spaces); manuscript folio and line
references are removed, and a word they interrupt is joined.

data/corrections.tsv holds the corrections to the as-printed files found by checking them against the
books ("old" replaced by "new"); they are applied before the conversion.
"""

from __future__ import annotations

import re
from pathlib import Path

import layout
import readable
from layout import BOLD, ITALIC, STAR, plain

HEADING = re.compile(r"^(#{2,6})\s+(.*)$")
# paragraphs of the fragments that break off in mid-sentence, where the printed page turns
RUNS_ON = re.compile(r"(?:’kuśala|na câpy)$")
APPARATUS = re.compile(r"⁽… ?| ?…⁾")

# file name -> (source markup, references removed from the text, rewordings of "conventions")
SPECS = {
    "mulamadhyamakakarika-ye-2011": ((), (), ()),
    "yuktisastikakarika-li-ye-2014": ((), (), ()),
    "ratnavali-phurtsham": (
        (), (r"\(\d{1,2}[ab]\d\)",),
        (("; (2a2) folio and line of Ms. A", ""),)),
    "vigrahavyavartani-yonezawa-2008": (
        (("**", BOLD),), (r"\[\d[ab]\d\]",),
        (("[1b3] folio and line of the manuscript; ", ""),
         ("⁽ ⁾ passages written above the line; ", "˪ virāma; "))),
    "yuktisastikavrtti-fragments-li-ye-2014": (
        (("**", BOLD), ("*", ITALIC)),
        (r"\([BC][rv]\d\)", r"\(P\d+[ab]\d, D\d+[ab]\d\)", r"▾"),
        (("; ▾ line break (folio and line numbers are given in the margin, here in brackets); r recto, v verso", ""),)),
}


def correct(name: str, body: str) -> str:
    table = Path(__file__).resolve().parent.parent / "data" / "corrections.tsv"

    def unescape(text):
        return re.sub(r"\\([\\n])", lambda m: "\n" if m[1] == "n" else "\\", text)

    for row in table.read_text(encoding="utf-8").split("\n")[1:]:
        if not row or row.split("\t")[0] != name:
            continue
        _, old, new = map(unescape, row.split("\t"))
        if body.count(old) != 1:
            raise SystemExit(f"{name}: data/corrections.tsv: {old!r} found {body.count(old)} times")
        body = body.replace(old, new)
    return body


def convert(path, front, body, log) -> str:
    markup, references, rewordings = SPECS[path.stem]
    if path.stem == "vigrahavyavartani-yonezawa-2008":  # (···n) brackets the words a footnote of the apparatus is on
        body = APPARATUS.sub("", body)
    body = correct(path.stem, body)
    body = body.strip("\n").replace("\\*", STAR)
    title_line, body = body.split("\n", 1)
    state: dict = {}
    for token, style in markup:  # "**" before "*", so that "***" is read as both
        body = layout.toggles(body, token, style, state)
    lines = layout.balance(body.split("\n"))
    blocks, block = [], []

    def flush():
        nonlocal block
        if not block:
            return
        if len(block) == 1:
            blocks.append(layout.para(block[0]))
        else:  # the editions set verse a line (or half verse) at a time: group the stanzas
            stanza = []
            for line in block:
                stanza.append(line)
                if readable.ends_stanza(plain(line)):
                    blocks.append(layout.verse(stanza))
                    stanza = []
            if stanza:
                blocks.append(layout.verse(stanza))
        block = []

    for line in lines:
        head = HEADING.match(line)
        if head:
            flush()
            blocks.append(layout.heading(len(head[1]), head[2]))
            continue
        if not plain(line).strip():
            flush()
            continue
        line = line.strip()
        for pattern in references:
            line = layout.delete(line, pattern, log, "manuscript folio and line references")
        if line:
            block.append(line)
    flush()
    joined: list = []
    for item in blocks:
        if joined and item[0] == "p" and joined[-1][0] == "p" and RUNS_ON.search(plain(joined[-1][1])):
            joined[-1] = layout.para(layout.join_two(joined[-1][1], item[1], log))
        else:
            joined.append(item)
    blocks = joined

    def literal(text):
        return text.replace(STAR, "*")

    blocks = [(b[0], b[1], literal(b[2])) if b[0] == "h" else
              (b[0], [literal(l) for l in b[1]]) if b[0] == "v" else (b[0], literal(b[1])) for b in blocks]
    front.remove("plain")
    front.rename("edition", "source_edition")
    for old, new in rewordings:
        front.replace("conventions", old, new)
    return layout.document(front, readable.escape(title_line[2:]), blocks)


if __name__ == "__main__":
    layout.run(convert, lambda front, body: front.get("plain") == "true")
