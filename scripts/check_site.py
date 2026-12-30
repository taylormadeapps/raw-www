#!/usr/bin/env python3
"""Check rendered sources and local resources for the RAW company and product site."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote
from xml.etree import ElementTree
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://www.ruminantaudioworks.com/"
SEARCH_PATHS = (
    "", "harmonculus/", "harmonculus/releases/", "harmonculus/guides/desktop/",
    "harmonculus/guides/mpc/", "vintage-vocoder/",
)
# The apex owns the Cloudflare invite rule. GitHub Pages serves the old www URL.
DISCORD = "https://ruminantaudioworks.com/discord"
DISCORD_PAGE = ROOT / "discord/index.html"
LABEL = "https://label.ruminantaudioworks.com/"
BLUESKY = "https://bsky.app/profile/ruminantaudioworks.bsky.social"
CSS_URL = re.compile(r"""url\(\s*['"]?([^'")]+)""")
refs = []
anchors = {}


class Resources(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.source = source
        self.refresh = []
        self.canonicals = []
        self.noindex = False
        self.in_footer = False
        self.label_links = []

    def handle_endtag(self, tag):
        if tag == "footer":
            self.in_footer = False

    def handle_starttag(self, tag, attrs):
        if tag == "footer":
            self.in_footer = True
        if tag == "a" and self.in_footer:
            link = dict(attrs)
            if link.get("href") == LABEL:
                self.label_links.append(link)
        if tag == "link":
            link = dict(attrs)
            if "canonical" in (link.get("rel") or "").lower().split():
                self.canonicals.append(link.get("href"))
        if tag == "meta":
            meta = dict(attrs)
            if (meta.get("name") or "").lower() in ("robots", "googlebot"):
                directives = re.split(r"[,\s]+", (meta.get("content") or "").lower())
                self.noindex |= "noindex" in directives or "none" in directives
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


def check_search_files(errors):
    try:
        robots = (ROOT / "robots.txt").read_text(encoding="utf-8").splitlines()
        if robots != ["User-agent: *", "Disallow:", f"Sitemap: {SITE}sitemap.xml"]:
            errors.append(("robots.txt", "allow crawling and advertise the RAW sitemap"))
    except OSError as exc:
        errors.append(("robots.txt", str(exc)))
    try:
        root = ElementTree.parse(ROOT / "sitemap.xml").getroot()
    except (OSError, ElementTree.ParseError) as exc:
        errors.append(("sitemap.xml", str(exc)))
        return
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    locations = [entry.findtext(ns + "loc") for entry in root]
    if (root.tag != ns + "urlset"
            or any(entry.tag != ns + "url" or len(entry.findall(ns + "loc")) != 1 for entry in root)
            or len(locations) != len(SEARCH_PATHS)
            or set(locations) != {SITE + path for path in SEARCH_PATHS}):
        errors.append(("sitemap.xml", "expected each RAW search URL exactly once"))
    for path in SEARCH_PATHS:
        if not (ROOT / path / "index.html").is_file():
            errors.append(("sitemap.xml", f"missing page for {SITE}{path}"))


def main():
    for renderer in ("company_products", "community", "harmonculus", "vintage_vocoder"):
        subprocess.run([sys.executable, "-B", ROOT / f"scripts/render_{renderer}.py", "--check"], check=True)
    errors = []
    check_search_files(errors)
    terms = ROOT / "terms/index.html"
    for source in ROOT.rglob("*"):
        if source.suffix not in (".css", ".html") or "templates" in source.parts or ".template." in source.name:
            continue
        body = source.read_text(encoding="utf-8")
        if source.suffix == ".html":
            anchors[source] = set()
            page = Resources(source)
            page.feed(body)
            if source.name == "index.html":
                if source != DISCORD_PAGE and (
                    len(page.label_links) != 1
                    or page.label_links[0].get("target") != "_blank"
                    or "noopener" not in (page.label_links[0].get("rel") or "").split()
                ):
                    errors.append((source.relative_to(ROOT), f"expected one safe footer link to {LABEL}"))
                path = source.relative_to(ROOT).as_posix().removesuffix("index.html")
                if path in SEARCH_PATHS:
                    if page.noindex or page.canonicals != [SITE + path]:
                        errors.append((path + "index.html", f"expected indexable page canonicalising to {SITE}{path}"))
                elif not page.noindex:
                    errors.append((path + "index.html", "indexable page missing from SEARCH_PATHS"))
            if source == DISCORD_PAGE and page.refresh != [f"0; url={DISCORD}"]:
                errors.append((source.relative_to(ROOT), "Discord redirect must use the apex URL"))
        refs.extend((source, url) for url in CSS_URL.findall(body))
    for policy in ("privacy/index.html", "site-data/index.html"):
        if refs.count((ROOT / policy, "/terms/")) != 1:
            errors.append((policy, "expected one link to the shared licence agreements"))
    for agreement in ("https://taype.ruminantaudioworks.com/terms/", "/harmonculus/eula/",
                      "https://mpc.ruminantaudioworks.com/laforge/EULA.md"):
        if refs.count((terms, agreement)) != 1:
            errors.append(("terms/index.html", f"expected one licence link to {agreement}"))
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
