#!/usr/bin/env python3
"""Lightweight checks for EasyTools static-site pages and local references."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
import sys

ROOT = Path(__file__).resolve().parents[1]

class PageAudit(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_seen = False
        self.in_title = False
        self.viewport_seen = False
        self.references = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "meta" and attrs.get("name", "").lower() == "viewport":
            self.viewport_seen = True
        for key in ("href", "src"):
            value = attrs.get(key)
            if value:
                self.references.append(value)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title and data.strip():
            self.title_seen = True

def local_target(page, reference):
    parsed = urlsplit(reference.strip())
    if parsed.scheme or parsed.netloc or not parsed.path:
        return None
    path = unquote(parsed.path)
    if path.startswith("/"):
        path = path.lstrip("/")
        # Support root-relative URLs written with the GitHub Pages project prefix.
        prefix = "Easy-tools/"
        if path.startswith(prefix):
            path = path[len(prefix):]
        target = ROOT / path
    else:
        target = page.parent / path
    target = target.resolve()
    try:
        target.relative_to(ROOT.resolve())
    except ValueError:
        return None
    if path.endswith("/"):
        target = target / "index.html"
    return target

def main():
    pages = sorted(ROOT.rglob("*.html"))
    errors = []
    checked_refs = 0
    for page in pages:
        parser = PageAudit()
        try:
            parser.feed(page.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{page.relative_to(ROOT)}: cannot parse HTML: {exc}")
            continue
        rel = page.relative_to(ROOT)
        if not parser.title_seen:
            errors.append(f"{rel}: missing or empty <title>")
        if not parser.viewport_seen:
            errors.append(f"{rel}: missing responsive viewport meta")
        for reference in parser.references:
            target = local_target(page, reference)
            if target is None:
                continue
            checked_refs += 1
            if not target.exists():
                errors.append(f"{rel}: broken local reference '{reference}'")

    print(f"Audited {len(pages)} HTML pages and {checked_refs} local references.")
    if errors:
        print("\n".join(f"ERROR: {item}" for item in errors))
        return 1
    print("PASS: titles, viewport metadata, and local references are valid.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
