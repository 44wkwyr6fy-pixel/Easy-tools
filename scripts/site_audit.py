#!/usr/bin/env python3
"""Lightweight checks for EasyTools static-site pages, local references, and JS syntax."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]

class PageAudit(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_seen = False
        self.in_title = False
        self.viewport_seen = False
        self.description_seen = False
        self.canonical_seen = False
        self.h1_count = 0
        self.noindex = False
        self.references = []
        self.inline_scripts = []
        self.in_script = False
        self.current_script = []
        self.skip_script = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "meta":
            name = attrs.get("name", "").lower()
            if name == "viewport":
                self.viewport_seen = True
            elif name == "description" and attrs.get("content", "").strip():
                self.description_seen = True
            elif name == "robots" and "noindex" in attrs.get("content", "").lower():
                self.noindex = True
        if tag == "link" and attrs.get("rel", "").lower() == "canonical" and attrs.get("href", "").strip():
            self.canonical_seen = True
        if tag == "h1":
            self.h1_count += 1
        if tag == "script":
            self.in_script = True
            self.current_script = []
            self.skip_script = bool(attrs.get("src")) or attrs.get("type", "").lower() in (
                "application/ld+json", "application/json", "importmap"
            )
        for key in ("href", "src"):
            value = attrs.get(key)
            if value:
                self.references.append(value)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "script" and self.in_script:
            source = "".join(self.current_script).strip()
            if not self.skip_script and source:
                self.inline_scripts.append(source)
            self.in_script = False
            self.current_script = []
            self.skip_script = False

    def handle_data(self, data):
        if self.in_title and data.strip():
            self.title_seen = True
        if self.in_script:
            self.current_script.append(data)

def local_target(page, reference):
    parsed = urlsplit(reference.strip())
    if parsed.scheme or parsed.netloc or not parsed.path:
        return None
    path = unquote(parsed.path)
    if path.startswith("/"):
        path = path.lstrip("/")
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
    checked_scripts = 0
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
        if not parser.noindex:
            if not parser.description_seen:
                errors.append(f"{rel}: missing meta description")
            if not parser.canonical_seen:
                errors.append(f"{rel}: missing canonical URL")
            if parser.h1_count != 1:
                errors.append(f"{rel}: expected exactly one H1, found {parser.h1_count}")
        for script in parser.inline_scripts:
            checked_scripts += 1
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as temp:
                temp.write(script)
                temp.flush()
                result = subprocess.run(["node", "--check", temp.name], capture_output=True, text=True)
            if result.returncode:
                detail = (result.stderr or result.stdout).strip().splitlines()
                message = detail[-1] if detail else "node --check failed"
                errors.append(f"{rel}: inline JavaScript syntax error: {message}")
        for reference in parser.references:
            target = local_target(page, reference)
            if target is None:
                continue
            checked_refs += 1
            if not target.exists():
                errors.append(f"{rel}: broken local reference '{reference}'")

    print(f"Audited {len(pages)} HTML pages, {checked_refs} local references, and {checked_scripts} inline JavaScript blocks; checked SEO descriptions, canonicals, and H1 structure on indexable pages.")
    if errors:
        print("\n".join(f"ERROR: {item}" for item in errors))
        return 1
    print("PASS: titles, viewport metadata, indexable-page SEO metadata, local references, and inline JavaScript syntax are valid.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
