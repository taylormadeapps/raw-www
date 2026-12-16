#!/usr/bin/env python3
"""Check rendered sources and local resources for the RAW company and product site."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://www.ruminantaudioworks.com/"
CSS_URL = re.compile(r"""url\(\s*['"]?([^'")]+)""")
refs = []
anchors = {}


class Resources(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.source = source

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if not value:
                continue
            if key in ("src", "href", "poster"):
                refs.append((self.source, value))
            elif key == "srcset":
                refs.extend((self.source, item.split()[0]) for item in value.split(",") if item.strip())
            elif key == "id":
                anchors[self.source].add(value)


def main():
    for renderer in ("company_products", "community", "harmonculus", "vintage_vocoder"):
        subprocess.run([sys.executable, "-B", ROOT / f"scripts/render_{renderer}.py", "--check"], check=True)
    for source in ROOT.rglob("*"):
        if source.suffix not in (".css", ".html") or "templates" in source.parts or ".template." in source.name:
            continue
        body = source.read_text(encoding="utf-8")
        if source.suffix == ".html":
            anchors[source] = set()
            Resources(source).feed(body)
        refs.extend((source, url) for url in CSS_URL.findall(body))
    errors = []
    edge = 0
    for source, url in refs:
        dest = urlsplit(urljoin(SITE + source.relative_to(ROOT).as_posix(), url))
        if dest.hostname != urlsplit(SITE).hostname:
            continue
        # Cloudflare handles this path before requests reach the static site.
        if dest.path == "/discord":
            edge += 1
            continue
        target = (ROOT / unquote(dest.path).lstrip("/")).resolve()
        if target.is_dir():
            target /= "index.html"
        if not target.is_relative_to(ROOT) or not target.is_file():
            errors.append((source.relative_to(ROOT), url))
        elif target in anchors and dest.fragment and unquote(dest.fragment) not in anchors[target]:
            errors.append((source.relative_to(ROOT), url))
    for source, url in errors:
        print(f"Unresolved link in {source} -> {url}", file=sys.stderr)
    print(f"{len(anchors)} pages, {len(refs)} references, {edge} Cloudflare routes, {len(errors)} unresolved local links")
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main())
