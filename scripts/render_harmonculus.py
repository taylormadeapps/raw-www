#!/usr/bin/env python3
"""Render or check the Harmonculus pages and PluginHub manifest."""

import argparse
import html
import json
import re
from datetime import date
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen

from render_product_sections import render_product_sections


PRODUCT = Path(__file__).resolve().parents[1] / "harmonculus"
TOKEN = re.compile(r"\{\{([a-zA-Z0-9_.]+)\}\}")
HISTORY_PAGE = PRODUCT / "releases/index.html"
HISTORY_DATA = HISTORY_PAGE.with_name("published-releases.json")
HISTORY_ENTRIES = "<!-- Published releases -->"
PLUGINHUB_MANIFEST = PRODUCT / "pluginhub.json"
DOWNLOAD_PAGE = "https://www.ruminantaudioworks.com/harmonculus/#download"
RELEASE_NOTES_PAGE = "https://www.ruminantaudioworks.com/harmonculus/releases/"
PAGES = (PRODUCT / "index.html", PRODUCT / "eula/index.html", HISTORY_PAGE)
MOONBASE = "https://ruminantaudioworks.moonbase.sh"
MOONBASE_PRODUCT = f"{MOONBASE}/api/customer/inventory/products/harmonculus"
MOONBASE_RELEASES = f"{MOONBASE_PRODUCT}/releases"
GUIDE_DOWNLOADS = {
    "desktop": "../../#download",
    "mpc": "https://mpc.ruminantaudioworks.com/harmonculus/#download",
}
TAYPE_PREVIEW = """
        <a class="screen-link taype-preview" href="https://taype.ruminantaudioworks.com/product/">
            <img class="screen" src="/assets/img/screenshot-tape-machine-960.webp"
                 srcset="/assets/img/screenshot-tape-machine-640.webp 640w, /assets/img/screenshot-tape-machine-960.webp 960w, /assets/img/screenshot-tape-machine-1280.webp 1280w"
                 sizes="(max-width: 56rem) 92vw, 50vw" width="960" height="591" loading="lazy" decoding="async"
                 alt="{{product.taype.preview.alt}}">
        </a>"""


def guide_templates() -> dict[Path, str]:
    directory = PRODUCT / "guides"
    template = (directory / "index.template.html").read_text(encoding="utf-8")
    pages = {}
    for platform, download_url in GUIDE_DOWNLOADS.items():
        source = template.replace("{{guide.platform}}", platform)
        source = source.replace("{{guide.download_url}}", download_url)
        for key in ("title", "description"):
            source = source.replace("{{guide.page." + key + "}}", "{{guide." + platform + "." + key + "}}")
        for edition in GUIDE_DOWNLOADS:
            current = ' aria-current="page"' if edition == platform else ""
            source = source.replace("{{guide." + edition + ".current}}", current)
        content = (directory / platform / "content.html").read_text(encoding="utf-8")
        pages[directory / platform / "index.html"] = source.replace("{{guide.content}}", content.rstrip("\n"))
    return pages


def fetch_moonbase_json(url: str) -> dict:
    request = Request(url, headers={"Accept": "application/json"})
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def fetch_release_history(expected_version: str) -> dict:
    product = fetch_moonbase_json(MOONBASE_PRODUCT)
    current = product["currentVersion"]
    if current != expected_version:
        raise ValueError(f"Moonbase lists {current} as current, expected {expected_version}")

    # Moonbase can retain an older platform installer during a staggered release.
    installers = {(item["platform"], item["name"]) for item in product["downloads"]}
    expected_installers = {
        ("Mac", f"Harmonculus-{current}-macos-universal.pkg"),
        ("Windows", f"Harmonculus-{current}-windows-x64.exe"),
    }
    if missing := expected_installers - installers:
        raise ValueError(f"Moonbase lacks the current PluginHub installers: {sorted(missing)}")

    endpoint = urlsplit(MOONBASE_RELEASES)
    url = f"{MOONBASE_RELEASES}?pageSize=100"
    visited = set()
    versions = set()
    releases = []
    while url:
        page = urlsplit(url)
        if url in visited or page._replace(query="") != endpoint:
            raise ValueError("Invalid Moonbase release history pagination")
        visited.add(url)
        response = fetch_moonbase_json(url)
        for release in response["items"]:
            version = release["version"]
            if not isinstance(version, str) or not version or version in versions:
                raise ValueError(f"Invalid or duplicate Moonbase release version: {version!r}")
            versions.add(version)
            published = date.fromisoformat(release["publishedAt"][:10]).isoformat()
            # Moonbase returns a sanitised HTML rendition of its published Markdown notes.
            notes = release.get("descriptionHtml", "")
            if not isinstance(notes, str) or (release.get("description") and not notes.strip()):
                raise ValueError(f"Missing rendered Moonbase release notes for {version}")
            releases.append({"version": version, "published": published, "notesHtml": notes.strip()})
        next_page = response.get("next")
        if bool(next_page) != response["hasMore"]:
            raise ValueError("Inconsistent Moonbase release history pagination")
        url = urljoin(url, next_page) if next_page else ""

    if current not in versions:
        raise ValueError(f"Moonbase release history does not include current version {current}")
    return {"currentVersion": current, "releases": releases}


def render_release_history(source: str, history: dict, download: str) -> str:
    rows = []
    for release in history["releases"]:
        version = release["version"]
        published = date.fromisoformat(release["published"])
        display_date = f"{published.day} {published:%B %Y}"
        href = "../#download"
        if version != history["currentVersion"]:
            query = urlencode({"product_id": "harmonculus", "version": version})
            href = f"{MOONBASE}/download?{query}"
        version = html.escape(version)
        link = f'<a href="{html.escape(href, quote=True)}">{download} {version}</a>'
        notes = release["notesHtml"]
        rows.append(
            '        <article class="release-history-entry">\n'
            f'            <h2>{version}</h2>\n'
            f'            <time datetime="{published}">{display_date}</time>\n'
            + (f'            <div class="release-history-notes">\n{notes}\n            </div>\n' if notes else "")
            + f"            <p>{link}</p>\n"
            "        </article>"
        )
    if source.count(HISTORY_ENTRIES) != 1:
        raise ValueError("Harmonculus release history template needs one release entry marker")
    return source.replace(HISTORY_ENTRIES, "\n\n".join(rows))


def render_pluginhub_manifest(version: str) -> str:
    manifest = {
        "vendor": "Ruminant Audio Works",
        "plugins": [{
            "name": "Harmonculus",
            "version": version,
            "platform": "all",
            "download_url": DOWNLOAD_PAGE,
            "release_notes_url": RELEASE_NOTES_PAGE,
            "category": "Synth",
            "subtype": "Additive resynthesis",
        }],
    }
    return json.dumps(manifest, indent=2) + "\n"


def write_release_history(history: dict, source: str) -> None:
    outputs = {
        HISTORY_DATA: json.dumps(history, ensure_ascii=False, indent=2) + "\n",
        HISTORY_PAGE: source,
        PLUGINHUB_MANIFEST: render_pluginhub_manifest(history["currentVersion"]),
    }
    with TemporaryDirectory(dir=HISTORY_DATA.parent, prefix=".release-history-") as directory:
        staging = Path(directory)
        backups = staging / "previous"
        backups.mkdir()
        for path, content in outputs.items():
            (staging / path.name).write_text(content, encoding="utf-8")
            if path.exists():
                copy2(path, backups / path.name)

        replaced = []
        try:
            for path in outputs:
                (staging / path.name).replace(path)
                replaced.append(path)
        except BaseException:
            for path in reversed(replaced):
                backup = backups / path.name
                if backup.exists():
                    backup.replace(path)
                else:
                    path.unlink()
            raise


def locale_values() -> dict[str, str]:
    catalogue = json.loads((PRODUCT / "locales/en-GB.json").read_text(encoding="utf-8"))
    if not all(isinstance(value, str) and value.strip() for value in catalogue.values()):
        raise ValueError("Every Harmonculus source-locale entry must be a nonempty string")
    return {key: html.escape(value, quote=True) for key, value in catalogue.items()}


def render() -> dict[Path, str]:
    values = locale_values()

    templates = {page: page.with_name("index.template.html").read_text(encoding="utf-8") for page in PAGES}
    product_page = PRODUCT / "index.html"
    templates[product_page] = render_product_sections(
        templates[product_page],
        extra_footer_links='<a href="eula/">{{product.footer.eula}}</a>',
        taype_preview=TAYPE_PREVIEW,
    )
    templates.update(guide_templates())
    used_keys = {key for template in templates.values() for key in TOKEN.findall(template)}
    missing = used_keys - values.keys()
    unused = values.keys() - used_keys
    if missing or unused:
        raise ValueError(f"Harmonculus catalogue mismatch: missing={sorted(missing)}, unused={sorted(unused)}")

    pages = {page: TOKEN.sub(lambda match: values[match[1]], template) for page, template in templates.items()}
    if any("{{" in source or "}}" in source for source in pages.values()):
        raise ValueError("Unresolved Harmonculus template token")
    history = json.loads(HISTORY_DATA.read_text(encoding="utf-8"))
    pages[HISTORY_PAGE] = render_release_history(pages[HISTORY_PAGE], history, values["product.download.title"])
    return {**pages, PLUGINHUB_MANIFEST: render_pluginhub_manifest(history["currentVersion"])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Refuse stale generated files without writing")
    mode.add_argument("--refresh-release-history", action="store_true", help="Refresh the release history and PluginHub manifest from Moonbase")
    parser.add_argument("--expected-version", help="Current published version expected when refreshing the release history")
    args = parser.parse_args()
    if args.refresh_release_history != bool(args.expected_version):
        parser.error("--refresh-release-history and --expected-version must be used together")
    if args.refresh_release_history:
        try:
            history = fetch_release_history(args.expected_version)
            values = locale_values()
            template = HISTORY_PAGE.with_name("index.template.html").read_text(encoding="utf-8")
            rendered = TOKEN.sub(lambda match: values[match[1]], template)
            source = render_release_history(rendered, history, values["product.download.title"])
            write_release_history(history, source)
        except (OSError, ValueError, KeyError, TypeError) as error:
            parser.exit(1, f"Could not refresh Harmonculus release history and PluginHub manifest: {error}\n")
        print(f"Refreshed Harmonculus release history and PluginHub manifest through {args.expected_version}")
        return
    for output, source in render().items():
        if args.check:
            if not output.is_file() or output.read_text(encoding="utf-8") != source:
                raise SystemExit(f"{output} is missing or stale. Run scripts/render_harmonculus.py")
        else:
            output.write_text(source, encoding="utf-8")
    print("Harmonculus pages and PluginHub manifest match their sources")


if __name__ == "__main__":
    main()
