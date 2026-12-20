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
# The apex owns the Cloudflare invite rule. GitHub Pages serves the old www URL.
DISCORD = "https://ruminantaudioworks.com/discord"
DISCORD_PAGE = ROOT / "discord/index.html"
BLUESKY = "https://bsky.app/profile/ruminantaudioworks.bsky.social"
CSS_URL = re.compile(r"""url\(\s*['"]?([^'")]+)""")
refs = []
anchors = {}


class Resources(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.source = source
        self.refresh = []

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            meta = dict(attrs)
            if meta.get("http-equiv", "").lower() == "refresh":
                self.refresh.append(meta.get("content"))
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
    errors = []
    for source in ROOT.rglob("*"):
        if source.suffix not in (".css", ".html") or "templates" in source.parts or ".template." in source.name:
            continue
        body = source.read_text(encoding="utf-8")
        if source.suffix == ".html":
            anchors[source] = set()
            page = Resources(source)
            page.feed(body)
            if source == DISCORD_PAGE and page.refresh != [f"0; url={DISCORD}"]:
                errors.append((source.relative_to(ROOT), "Discord redirect must use the apex URL"))
        refs.extend((source, url) for url in CSS_URL.findall(body))
    for page in ("index.html", "harmonculus/index.html", "vintage-vocoder/index.html", "discord/index.html"):
        if (ROOT / page, DISCORD) not in refs:
            errors.append((page, f"missing Discord link to {DISCORD}"))
    for page in ("index.html", "harmonculus/index.html", "vintage-vocoder/index.html"):
        if refs.count((ROOT / page, BLUESKY)) != 1:
            errors.append((page, f"expected one Bluesky link to {BLUESKY}"))
    for source, url in refs:
        dest = urlsplit(urljoin(SITE + source.relative_to(ROOT).as_posix(), url))
        if dest.hostname != urlsplit(SITE).hostname:
            continue
        target = (ROOT / unquote(dest.path).lstrip("/")).resolve()
        if target.is_dir():
            target /= "index.html"
        if not target.is_relative_to(ROOT) or not target.is_file():
            errors.append((source.relative_to(ROOT), url))
        elif target in anchors and dest.fragment and unquote(dest.fragment) not in anchors[target]:
            errors.append((source.relative_to(ROOT), url))
    for source, url in errors:
        print(f"Link check failed in {source} -> {url}", file=sys.stderr)
    print(f"{len(anchors)} pages, {len(refs)} references, {len(errors)} link errors")
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main())
