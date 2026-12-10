#!/usr/bin/env python3
"""
diff_surface.py -- list the BIP-0039 words written in a saved source surface and
flag the ones no pool file in this folder already carries.

A surface is a file saved from an author page: the raw HTML of the blog post or
of the video watch page (as archived), a description copied to a text file, or
the output of a frame read. HTML is NOT reduced to its visible prose: tag
bodies, attribute values (alt, title, content, href slugs) and embedded JSON
are all tokenized, because `fork` was found in an `article:tag` element that
every prose-only read had missed.

For each dictionary word found the script prints how often it occurs, whether
it is already known (reading-order pool, on-screen list, spoken list, anchors,
fork) and one short context per occurrence class so the reader can tell a
planted word from page chrome.

USAGE
  python3 tools/diff_surface.py --wordlist bip39_english.txt FILE [FILE ...]
  python3 tools/diff_surface.py --selftest --wordlist bip39_english.txt

Dependencies: stdlib only.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import sweep_reading_order as ro  # noqa: E402

TOKEN = re.compile(r"[a-z]+")


def known_words():
    """word -> where this folder already records it."""
    known = {}
    with open(os.path.join(FOLDER, "data", "reading-order-pool.json"), encoding="utf-8") as fh:
        pool = json.load(fh)
    for key in ("video_pre_fog", "video_between_fog_and_parrot",
                "post_reading_order_after_dutch"):
        for w in pool[key]:
            known.setdefault(w, "pool:" + key)
    for w in pool["anchors"]:
        known.setdefault(w, "anchor")
    known.setdefault("fork", "floater (post tag)")
    path = os.path.join(FOLDER, "data", "video-onscreen-words.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            vid = json.load(fh)
        for w in vid.get("onscreen_not_in_pool", []):
            known.setdefault(w, "on-screen (720p read)")
        for w in vid.get("spoken_not_in_pool", []):
            known.setdefault(w, "spoken only")
    return known


def unescape_layers(text):
    """Undo HTML entities and the \\uXXXX / \\n escapes of embedded JSON, so a
    word written inside a script block tokenizes the same as one in prose."""
    text = html.unescape(text)
    text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), text)
    text = re.sub(r"\\[nrt/]", " ", text)
    return text


def scan(text, index_of):
    """Yield (word, char offset) for every whole-token dictionary word."""
    low = unescape_layers(text).lower()
    for m in TOKEN.finditer(low):
        if m.group(0) in index_of:
            yield m.group(0), m.start(), low


def context(low, pos, word, width=45):
    a = max(0, pos - width)
    b = min(len(low), pos + len(word) + width)
    return re.sub(r"\s+", " ", low[a:b]).strip()


def report(path, index_of, known, max_ctx):
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    found = {}
    low = ""
    for w, pos, low in scan(text, index_of):
        found.setdefault(w, []).append(pos)
    new = sorted(w for w in found if w not in known)
    print("== %s: %d distinct dictionary words, %d not recorded anywhere in this folder"
          % (path, len(found), len(new)))
    for w in new:
        print("NEW  %-10s x%d" % (w, len(found[w])))
        seen = set()
        for pos in found[w]:
            c = context(low, pos, w)
            if c in seen:
                continue
            seen.add(c)
            print("       ... %s ..." % c)
            if len(seen) >= max_ctx:
                break
    weak = sorted(w for w in found if known.get(w, "").startswith(("on-screen", "spoken")))
    if weak:
        print("recorded only as on-screen or spoken, now also written here: %s" % ", ".join(weak))
    return found, new


def cmd_selftest(args):
    words, index_of = ro.load_wordlist(args.wordlist)
    known = known_words()
    ok = True
    # A word nobody has recorded, planted in 4 places a prose read would miss.
    plant = next(w for w in words if w not in known)
    sample = (
        '<html><head><meta property="article:tag" content="ethereum %s" />'
        '<script type="application/ld+json">{"keywords":"a\\u0020%s\\nb"}</script></head>'
        '<body><img src="x.png" alt="%s" title="Round" /><p>dutch cattle &amp; %s.</p>'
        '</body></html>' % (plant, plant, plant, plant))
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as fh:
        fh.write(sample)
        tmp = fh.name
    try:
        found, new = report(tmp, index_of, known, 4)
    finally:
        os.unlink(tmp)
    p = len(found.get(plant, [])) == 4
    print("planted word %r found in meta, JSON, alt and prose (4 of 4): %s"
          % (plant, "OK" if p else "FAIL"))
    ok &= p
    p = plant in new and "round" in new
    print("planted word and the tag word round are flagged NEW: %s" % ("OK" if p else "FAIL"))
    ok &= p
    p = "dutch" in found and "dutch" not in new and "cattle" not in new
    print("already recorded words are found but not flagged: %s" % ("OK" if p else "FAIL"))
    ok &= p
    print("SELFTEST OK" if ok else "SELFTEST FAILED")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="BIP-0039 words in a saved surface, "
                                             "diffed against this folder's pools")
    ap.add_argument("--wordlist", default=os.environ.get("BIP39_WORDLIST", "bip39_english.txt"))
    ap.add_argument("--contexts", type=int, default=3,
                    help="distinct contexts to print per new word")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("files", nargs="*")
    args = ap.parse_args()
    if args.selftest:
        return cmd_selftest(args)
    if not args.files:
        ap.print_help()
        return 0
    words, index_of = ro.load_wordlist(args.wordlist)
    known = known_words()
    for path in args.files:
        report(path, index_of, known, args.contexts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
