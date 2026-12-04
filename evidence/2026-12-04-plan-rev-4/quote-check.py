#!/usr/bin/env python3
"""quote-check: compare every quotation of plan rev 4 with the place it is taken from (item #141).

  python3 quote-check.py PLAN.md quotations.json REPO_ROOT OWNER_WORDS.txt

Every span of the plan between two double quote marks has one class in quotations.json, by its exact text:
  web    taken from a web page: the page is fetched and the words are looked for in its text
  repo   taken from a file of this repository: looked for in that file
  owner  the owner's words: looked for in the messages of the export (owner-words-export.py), that is in what
         stands between `Text: ` and the `Row` line that closes each message, and nowhere else in that file. Limit:
         a line that starts with `Text: ` inside another entry of the export (an answer, a command) is read as a
         message too
  term   a term or a label of this plan, no quotation: listed, not compared
A span without a class fails the run, so a quotation added later cannot go unchecked; so does a text listed twice
in quotations.json, which would otherwise keep only the last of its classes. Nothing is written but the report on
standard output; a fetched page is named by its length and sha256 and is not kept. The report names the sha256 of
the files it was made from: the plan, this script, the table, the export and each file of this repository it
compares with.

Compared after the same reduction on both sides: HTML tags and entities resolved, typographic quote marks and
dashes made plain, backticks dropped (the plan marks code with them, a page does not), runs of white space made one
space. The comparison keeps upper and lower case. A page whose text is built by a script is also searched in its
source with JSON escapes resolved.

Exit codes: 0 every span has a class and every compared quotation was found; 1 otherwise; 2 usage.
Standard library only. The one thing that leaves the machine is a GET of each public page named in quotations.json.
"""
import collections
import datetime
import hashlib
import html
import html.parser
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request

AGENT = "agent-change-control-quote-check/1 (python-urllib; reads public pages a plan quotes)"
PLAIN = {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
         "\u2011": "-", "\u00a0": " ", "\u200b": "", "\u00ad": "", "`": ""}
MESSAGE = re.compile(r"^Text: (.*?)\n^Row \d+, sha256 of the row [0-9a-f]{64}$", re.S | re.M)  # one in the export


def digest(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reduce(text: str) -> str:
    text = html.unescape(text)
    for old, new in PLAIN.items():
        text = text.replace(old, new)
    return re.sub(r"\s+", " ", text).strip()


class Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def page_texts(body: bytes) -> list:
    """The page's visible text, its text with inline tags closed up, and its source with JSON escapes resolved."""
    raw = body.decode("utf-8", "replace")
    reader = Text()
    try:
        reader.feed(raw)
    except Exception:  # a page the parser cannot read is still searched in its source
        pass
    unescaped = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), raw)
    unescaped = unescaped.replace('\\"', '"').replace("\\n", " ").replace("\\/", "/")
    return [reduce(" ".join(reader.parts)), reduce("".join(reader.parts)), reduce(re.sub(r"<[^>]+>", "", unescaped))]


def fetch(url: str) -> tuple:
    """(body or None, note)."""
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "text/html,*/*;q=0.8",
                                                   "Accept-Language": "en"})
    last = ""
    for _ in range(2):
        try:
            with urllib.request.urlopen(request, timeout=40) as answer:
                body = answer.read(12_000_000)
                return body, f"HTTP {answer.status}, {len(body)} bytes, sha256 {hashlib.sha256(body).hexdigest()}"
        except urllib.error.HTTPError as exc:
            last = f"HTTP {exc.code}"
        except (urllib.error.URLError, OSError, ValueError) as exc:
            last = f"{type(exc).__name__}: {str(exc)[:120]}"
    return None, last


def spans(plan: str) -> list:
    """[(line number, text)] for every pair of double quote marks, paired in order on each line."""
    out = []
    for number, line in enumerate(plan.split("\n"), 1):
        marks = [i for i, ch in enumerate(line) if ch == '"']
        if len(marks) % 2:
            out.append((number, None))
        out += [(number, line[a + 1:b]) for a, b in zip(marks[0::2], marks[1::2])]
    return out


def main(argv: list) -> int:
    if len(argv) != 4:
        sys.stderr.write(__doc__)
        return 2
    plan = pathlib.Path(argv[0]).read_text(encoding="utf-8")
    table = json.loads(pathlib.Path(argv[1]).read_text(encoding="utf-8"))
    root, owner_file = pathlib.Path(argv[2]), pathlib.Path(argv[3])
    listed = [(quote, ("web", page["url"])) for page in table["web"] for quote in page["quotes"]]
    listed += [(quote, ("repo", entry["file"])) for entry in table["repo"] for quote in entry["quotes"]]
    listed += [(quote, ("owner", owner_file.name)) for quote in table["owner"]]
    listed += [(quote, ("term", "")) for quote in table["term"]]
    cls = dict(listed)
    twice = sorted(quote for quote, n in collections.Counter(quote for quote, _ in listed).items() if n > 1)
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"quote-check, run {now}")
    owner_texts = [reduce(text) for text in MESSAGE.findall(owner_file.read_text(encoding="utf-8"))]
    print(f"plan: {pathlib.Path(argv[0]).name}, sha256 {digest(pathlib.Path(argv[0]))}")
    print(f"this script: sha256 {digest(pathlib.Path(__file__))}")
    print(f"table: {pathlib.Path(argv[1]).name}, sha256 {digest(pathlib.Path(argv[1]))}")
    print(f"owner's words: {owner_file.name}, sha256 {digest(owner_file)}, {len(owner_texts)} messages")
    print()
    found_spans = spans(plan)
    bad = 0
    for number, text in found_spans:
        if text is None:
            print(f"FAIL  line {number}: an odd number of double quote marks")
            bad += 1
        elif text not in cls:
            print(f"FAIL  line {number}: no class for: {text}")
            bad += 1
    in_plan = {text for _, text in found_spans}
    for quote in cls:
        if quote not in in_plan:
            print(f"FAIL  in quotations.json but not in the plan: {quote}")
            bad += 1
    for quote in twice:
        print(f"FAIL  listed more than once in quotations.json: {quote}")
        bad += 1
    counts = {"web": [0, 0], "repo": [0, 0], "owner": [0, 0]}
    pages = {}
    for page in table["web"]:
        body, note = fetch(page["url"])
        pages[page["url"]] = (page_texts(body) if body is not None else None, note)
        print(f"PAGE  {page['url']}\n      {note}")
    print()
    files = {}
    for entry in table["repo"]:
        files[entry["file"]] = reduce((root / entry["file"]).read_text(encoding="utf-8"))
        print(f"FILE  {entry['file']}\n      sha256 {digest(root / entry['file'])}")
    print()
    for number, text in found_spans:
        if text is None or text not in cls:
            continue
        kind, where = cls[text]
        if kind == "term":
            print(f"term   line {number}: {text}")
            continue
        wanted = reduce(text)
        if kind == "web":
            texts, note = pages[where]
            if texts is None:
                ok, why = False, f"page not fetched ({note})"
            else:
                ok, why = any(wanted in t for t in texts), "not in the page's text"
        elif kind == "repo":
            ok, why = wanted in files[where], "not in the file"
        else:
            ok, why = any(wanted in message for message in owner_texts), "not in a message of the export"
        counts[kind][0 if ok else 1] += 1
        bad += 0 if ok else 1
        mark = "found " if ok else "FAIL  "
        print(f"{mark} line {number} [{kind}: {where}]{'' if ok else ' ' + why}\n        {text}")
    print()
    for kind, (ok, missing) in counts.items():
        print(f"{kind}: {ok} found, {missing} not found")
    print(f"spans in the plan: {len(found_spans)}; result: {'PASS' if not bad else f'FAIL ({bad})'}")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
