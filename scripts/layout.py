"""Steps shared by the format_texts.py scripts that sit beside readable.py.

This file is kept identical in iriab, wikisource, nagarjuna, schoyen and mahavastu. It adds to
readable.py what a script needs to rewrite files that are already Markdown or plain
transcription: front matter edited line by line (so no YAML library is needed), markup carried
through the editing as invisible marks, removal of references with a record of what was removed,
joining of lines, and the writing of a file.
"""

from __future__ import annotations

import collections
import json
import os
import re
import unicodedata
from pathlib import Path

import readable

# Marks standing for emphasis while a line is edited (private-use characters).
BOLD, ITALIC, STRIKE = "bold", "italic", "strike"
OPEN = {BOLD: "\ue000", ITALIC: "\ue002", STRIKE: "\ue004"}
SHUT = {BOLD: "\ue001", ITALIC: "\ue003", STRIKE: "\ue005"}
TOKEN = {BOLD: "**", ITALIC: "*", STRIKE: "~~"}
STAR = "\ue008"  # a literal asterisk while markup is being read
UNDER = "\ue009"
DOUBLE_UNDER = "\ue00a"
NOTE = "\ue010"  # NOTE + number + NOTE: a footnote reference
CONT = "\ue00b"  # at the end of a line: the next line continues it (a page comment stood between)
MARKS = "".join(OPEN.values()) + "".join(SHUT.values())
MARK_RE = re.compile(f"[{MARKS}{CONT}]|{NOTE}\\d+{NOTE}")
# Pairs (last word of a line, first word of the next) that are one word divided at the line end without
# a hyphen, as listed in data/joins.tsv; a script sets this for the file it is converting.
GLUED: set = set()


def plain(text: str) -> str:
    return MARK_RE.sub("", text)


class Log:
    """What was removed from a file, by rule, and counts of the joins made."""

    def __init__(self):
        self.removed: list[tuple[str, str]] = []
        self.added: list[tuple[str, str]] = []
        self.counts: collections.Counter = collections.Counter()

    def remove(self, rule: str, text: str):
        if text.strip():
            self.removed.append((rule, plain(text)))
            self.counts[rule] += 1

    def add(self, rule: str, text: str):
        self.added.append((rule, plain(text)))


# ---------------------------------------------------------------- front matter

class FrontMatter:
    """Front matter as a list of [key, text after the colon (with any continuation lines)]."""

    def __init__(self, block: str):
        self.entries: list[list[str]] = []
        for line in block.split("\n"):
            match = re.match(r"([A-Za-z_][\w-]*):(.*)$", line)
            if match:
                self.entries.append([match[1], match[2]])
            elif self.entries:
                self.entries[-1][1] += "\n" + line

    def keys(self):
        return [k for k, _ in self.entries]

    def raw(self, key):
        return next((v for k, v in self.entries if k == key), None)

    def get(self, key):
        raw = self.raw(key)
        if raw is None:
            return None
        text = raw.strip()
        if text.startswith(">"):
            return " ".join(l.strip() for l in text.split("\n")[1:])
        if text.startswith('"'):
            try:
                return json.loads(text)
            except ValueError:
                return text[1:-1]
        if text.startswith("'"):
            return text[1:-1].replace("''", "'")
        return text

    def set(self, key, value, after=None):
        """Write a value (a string is quoted, a boolean or a number is written bare)."""
        text = " " + (json.dumps(value, ensure_ascii=False) if isinstance(value, str) else json.dumps(value))
        if key in ("script", "language"):
            text = f" {value}"
        for entry in self.entries:
            if entry[0] == key:
                entry[1] = text
                return
        at = self.keys().index(after) + 1 if after in self.keys() else len(self.entries)
        self.entries.insert(at, [key, text])

    def remove(self, key):
        self.entries = [e for e in self.entries if e[0] != key]

    def rename(self, old, new):
        """Rename a key; if the new key exists already, merge the two."""
        if old not in self.keys():
            return
        if new in self.keys():
            a, b = self.get(old), self.get(new)
            if a not in b:
                self.set(new, a if b in a else f"{b}; {a}")
            self.remove(old)
        else:
            for entry in self.entries:
                if entry[0] == old:
                    entry[0] = new

    def replace(self, key, old, new):
        """Reword part of a value; it must be there."""
        value = self.get(key)
        if value is None or old not in value:
            raise ValueError(f"{key}: {old!r} not found")
        self.set(key, re.sub(r" {2,}", " ", value.replace(old, new)).strip(" ;,"))

    def dump(self):
        return "---\n" + "".join(f"{k}:{v}\n" for k, v in self.entries) + "---\n"


def split_file(text: str):
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not match:
        raise ValueError("no front matter")
    return FrontMatter(match[1]), text[match.end():]


# ---------------------------------------------------------------- markup

def toggles(text: str, token: str, style: str, state: dict) -> str:
    """Turn a paired source token (such as ** or __) into emphasis marks."""
    parts = text.split(token)
    out = parts[0]
    for part in parts[1:]:
        state[style] = not state.get(style, False)
        out += (OPEN if state[style] else SHUT)[style] + part
    return out


def balance(lines: list[str]) -> list[str]:
    """Make every line open and close its own emphasis, carrying it over from line to line."""
    result, carried = [], []
    opens = {v: k for k, v in OPEN.items()}
    shuts = {v: k for k, v in SHUT.items()}
    for line in lines:
        head = "".join(OPEN[s] for s in carried)
        for char in line:
            if char in opens and opens[char] not in carried:
                carried.append(opens[char])
            elif char in shuts and shuts[char] in carried:
                carried.remove(shuts[char])
        tail = "".join(SHUT[s] for s in reversed(carried))
        result.append(head + line + tail if line.strip() else line)
    return result


def _is_space(char):
    return char == "" or char.isspace()


def _is_punct(char):
    return char != "" and unicodedata.category(char)[0] in "PS"


def render(text: str) -> str:
    """One line or paragraph carrying marks, as Markdown: source text escaped, emphasis written."""
    chars, styles, active, notes = [], [], set(), {}
    opens = {v: k for k, v in OPEN.items()}
    shuts = {v: k for k, v in SHUT.items()}
    for piece in re.split(f"({NOTE}\\d+{NOTE})", text):
        if piece.startswith(NOTE):
            notes.setdefault(len(chars), []).append(piece.strip(NOTE))
            continue
        for char in piece:
            if char == CONT:
                continue
            if char in opens:
                active.add(opens[char])
            elif char in shuts:
                active.discard(shuts[char])
            else:
                if char == " " and chars and chars[-1] == " ":
                    continue
                chars.append(char)
                styles.append(set(active))
    n = len(chars)
    # Two stretches of the same emphasis with only a space between them are one.
    for k in range(1, n - 1):
        if chars[k] == " ":
            styles[k] = styles[k] | (styles[k - 1] & styles[k + 1])
    # Markdown cannot cross two stretches: where italics run into bold and out of it, the italics yield.
    def runs(style):
        k = 0
        while k < n:
            j = k + 1
            while j < n and (style in styles[j]) == (style in styles[k]):
                j += 1
            if style in styles[k]:
                yield set(range(k, j))
            k = j

    for slant in list(runs(ITALIC)):
        for heavy in list(runs(BOLD)):
            if slant & heavy and not (slant <= heavy or heavy <= slant):
                for k in slant & heavy:
                    styles[k] = styles[k] - {ITALIC}
    # Italics that stop where bold starts (or the reverse), with no space between, cannot be written:
    # the stretch that stops is cut back to the last space.
    for a, b in ((ITALIC, BOLD), (BOLD, ITALIC)):
        for k in range(1, n):
            if (a in styles[k - 1] and a not in styles[k] and b in styles[k] and b not in styles[k - 1]
                    and not (chars[k].isspace() or chars[k - 1].isspace())):
                j = k - 1
                while j >= 0 and a in styles[j] and not chars[j].isspace():
                    styles[j] = styles[j] - {a}
                    j -= 1
    # Fit every stretch of emphasis to what Markdown can open and close.
    for style in (BOLD, ITALIC, STRIKE):
        on = [style in s for s in styles]
        changed = True
        while changed:
            changed = False
            i = 0
            while i < n:
                if not on[i]:
                    i += 1
                    continue
                j = i
                while j < n and on[j]:
                    j += 1
                before = chars[i - 1] if i else ""
                after = chars[j] if j < n else ""
                first, last = chars[i], chars[j - 1]
                if first.isspace() or (_is_punct(first) and not (_is_space(before) or _is_punct(before))):
                    on[i] = False
                    changed = True
                elif last.isspace() or (_is_punct(last) and not (_is_space(after) or _is_punct(after))):
                    on[j - 1] = False
                    changed = True
                i = j
        # A stretch of nothing but signs carries no emphasis worth keeping.
        i = 0
        while i < n:
            j = i
            while j < n and on[j] == on[i]:
                j += 1
            if on[i] and not any(c.isalnum() for c in chars[i:j]):
                on[i:j] = [False] * (j - i)
            i = j
        for k in range(n):
            styles[k].discard(style)
            if on[k]:
                styles[k].add(style)
    def stretch(style, k):
        j = k
        while j < n and style in styles[j]:
            j += 1
        return chars[k - 1] if k else "", chars[j] if j < n else ""

    # Where bold and italic meet, "_" and "__" are unambiguous if both ends stand at a word's edge.
    # Italics written with "_" go inside "**"; otherwise bold takes "__".
    mixed = any(BOLD in s for s in styles) and any(ITALIC in s for s in styles)
    free = {s: all(all(_is_space(c) or _is_punct(c) for c in stretch(s, k)) for k in range(n)
                   if s in styles[k] and (k == 0 or s not in styles[k - 1])) for s in (BOLD, ITALIC)}
    def fits(style, k):
        return all(_is_space(c) or _is_punct(c) for c in stretch(style, k))

    if mixed and not free[BOLD]:  # inside such bold, italics within a word cannot be written
        heavy = list(runs(BOLD))
        for slant in list(runs(ITALIC)):
            if slant not in heavy and any(BOLD in styles[k] for k in slant) and not fits(ITALIC, min(slant)):
                for k in slant:
                    styles[k] = styles[k] - {ITALIC}
    def both(k):  # bold and italics over exactly the same stretch: "***" serves
        return next((r for r in runs(ITALIC) if k in r), None) in list(runs(BOLD))

    out, stack = [], []
    for k in range(n + 1):
        wanted = styles[k] if k < n else set()
        while any(s not in wanted for s, _ in stack):
            out.append(stack.pop()[1])
        for number in notes.get(k, []):
            out.append(f"{NOTE}{number}{NOTE}")
        for s in (BOLD, ITALIC, STRIKE):
            if s in wanted and all(s != held for held, _ in stack):
                mark = (OPEN[s], SHUT[s])
                if mixed and s == ITALIC and fits(ITALIC, k) and not both(k):
                    mark = (UNDER, UNDER)
                elif mixed and s == BOLD and free[BOLD] and not free[ITALIC]:
                    mark = (DOUBLE_UNDER, DOUBLE_UNDER)
                stack.append((s, mark[1]))
                out.append(mark[0])
        if k < n:
            out.append(chars[k])
    escaped = readable.escape("".join(out).strip())
    for style in (BOLD, ITALIC, STRIKE):
        escaped = escaped.replace(OPEN[style], TOKEN[style]).replace(SHUT[style], TOKEN[style])
    escaped = escaped.replace(UNDER, "_").replace(DOUBLE_UNDER, "__")
    return re.sub(f"{NOTE}(\\d+){NOTE}", r"[^\1]", escaped)


# ---------------------------------------------------------------- removal

def delete(line: str, pattern, log: Log, rule: str) -> str:
    """Delete every match of a pattern (its group "x" if it has one), looking past emphasis marks."""
    pattern = re.compile(pattern) if isinstance(pattern, str) else pattern
    index, i = [], 0
    note = re.compile(f"{NOTE}\\d+{NOTE}")
    while i < len(line):
        found = note.match(line, i)
        if found:
            i = found.end()
            continue
        if line[i] not in MARKS + CONT:
            index.append(i)
        i += 1
    text = "".join(line[i] for i in index)
    drop = set()
    for match in pattern.finditer(text):
        group = "x" if "x" in pattern.groupindex else 0
        start, end = match.span(group)
        if end > start:
            log.remove(rule, text[start:end])
            drop.update(index[start:end])
    if not drop:
        return line
    return tidy("".join(c for i, c in enumerate(line) if i not in drop))


def tidy(line: str) -> str:
    """No doubled spaces (even across emphasis marks), none at the ends, no emptied emphasis."""
    line = line.replace(" ", " ").replace("\t", " ")
    for style in OPEN:
        line = re.sub(f"{OPEN[style]}(\\s*){SHUT[style]}", r"\1", line)
    line = re.sub(f" ([{MARKS}]*) +", r" \1", line)
    line = re.sub(" {2,}", " ", line)
    line = re.sub(f"^([{MARKS}]*) +", r"\1", line)
    line = re.sub(f" +([{MARKS}]*)$", r"\1", line)
    return line if plain(line).strip() else ""


# ---------------------------------------------------------------- joining

LETTER = r"[^\W\d_]|[ऀ-ॣॱ-ॿ̀-ͯ]"
OPENERS = "([<‹«{⟨"
CLOSERS = ")]>›»}⟩"


def join_two(left: str, right: str, log: Log, compound=False, count=True) -> str:
    """Join two source lines. A word divided by a hyphen at the line end is made whole."""
    if not plain(left).strip():
        return left + right
    if not plain(right).strip():
        return left + right
    a, b = plain(left).rstrip(), plain(right).lstrip()
    if GLUED and (a.split()[-1], b.split()[0]) in GLUED:
        log.counts["words joined across a line end"] += 1
        log.add("words joined across a line end", f"{a.split()[-1]} | {b.split()[0]}")
        return left.rstrip().rstrip(CONT) + right.lstrip()
    # "(xx-) y": the editor's bracket closes after the line-end hyphen
    closed = re.search(rf"(?:{LETTER})-([\]\)}}>]+)$", a)
    if closed and not compound and (b[0] in OPENERS or (closed[1][0] in ")]" and re.match(LETTER, b[0]))):
        cut = left.rstrip()
        at = cut.rfind("-")
        log.counts["words joined at a line-end hyphen"] += 1
        log.remove("line-end hyphen", "-")
        return cut[:at] + cut[at + 1:] + right.lstrip()
    divided = len(a) > 1 and a.endswith("-") and (re.match(LETTER, a[-2]) or a[-2] in CLOSERS)
    # a sandhi consonant written between hyphens (-m-) may begin the next line
    compound = compound or (divided and bool(re.match(r"[^\W\d_aāiīuūeo]-", b)))
    if divided and (re.match(LETTER, b[0]) or b[0] in OPENERS):
        cut = left.rstrip()
        # keep the hyphen where it is the editor's own: compounds, and sandhi consonants (-m-)
        if not (compound or re.search(r"-[^\W\d_]-$", a)):
            at = cut.rfind("-")
            cut = cut[:at] + cut[at + 1:]
            log.counts["words joined at a line-end hyphen"] += 1
            log.remove("line-end hyphen", "-")
        else:
            log.counts["line-end hyphen kept (compound or sandhi)"] += 1
        return cut + right.lstrip()
    if count:
        log.counts["lines joined with a space"] += 1
    return left.rstrip().rstrip(CONT) + " " + right.lstrip()


def join(lines: list[str], log: Log, compound=False, count=True) -> str:
    text = ""
    for line in lines:
        text = join_two(text, line, log, compound, count) if text else line
    return tidy(text)


def ends_divided(line: str) -> bool:
    return bool(re.search(r"([^\W\d_]|[ऀ-ॣ\]\)>])-[\]\)}>]*$", plain(line).rstrip()))


def paragraphs(text: str) -> list[str]:
    """readable.paragraphs for text that carries marks."""
    return [p for p in balance(readable.paragraphs(text)) if plain(p).strip()]


# ---------------------------------------------------------------- blocks and files

def heading(level: int, text: str):
    return ("h", level, text)


def para(text: str):
    return ("p", text)


def verse(lines: list[str]):
    return ("v", [l for l in lines if plain(l).strip()])


def markdown(blocks: list, notes: list[str] = ()) -> str:
    out = []
    for block in blocks:
        if block[0] == "h":
            # a number opening a heading cannot start a list, so it needs no backslash
            out.append("#" * block[1] + " " + re.sub(r"^(\d{1,9})\\([.)])", r"\1\2", render(block[2])))
        elif block[0] == "p":
            if plain(block[1]).strip() or NOTE in block[1]:
                out.append(render(block[1]))
        elif block[0] == "v":
            if block[1]:
                out.append(readable.verse([render(l) for l in block[1]]))
        elif block[0] == "raw":
            out.append(block[1])
    for number, note in enumerate(notes, 1):
        out.append(f"[^{number}]: {render(note)}")
    return "\n\n".join(out)


def document(front: FrontMatter, title: str, blocks: list, notes: list[str] = ()) -> str:
    """A whole file: front matter, "# Title" and the blocks separated by blank lines."""
    text = f"{front.dump()}\n# {title}\n\n{markdown(blocks, notes)}\n"
    return unicodedata.normalize("NFC", text)


def run(convert, needs, pattern="texts/**/*.md", report=True):
    """Rewrite every file that is still in the old layout; leave converted files as they are."""
    root = Path(__file__).resolve().parent.parent
    total, changed, skipped = collections.Counter(), 0, 0
    logs = {}
    for path in sorted(root.glob(pattern)):
        text = path.read_text(encoding="utf-8")
        front, body = split_file(text)
        if not needs(front, body):
            skipped += 1
            continue
        log = Log()
        result = convert(path, front, body, log)
        path.write_text(result, encoding="utf-8")
        changed += 1
        total.update(log.counts)
        logs[str(path.relative_to(root))] = {"removed": log.removed, "added": log.added, "counts": log.counts}
    print(f"converted {changed} files; {skipped} already in the new layout")
    if report:
        for rule, number in sorted(total.items()):
            print(f"  {rule}: {number}")
    if os.environ.get("FORMAT_LOG"):  # the record of removals, for checking a conversion
        record = Path(os.environ["FORMAT_LOG"])
        if record.exists():
            logs = {**json.loads(record.read_text(encoding="utf-8")), **logs}
        record.write_text(json.dumps(logs, ensure_ascii=False), encoding="utf-8")
