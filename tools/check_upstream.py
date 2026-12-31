#!/usr/bin/env python3
"""Upstream watchdog: checks that what the packs depend on still exists upstream.

1. Every add-on the packs require (and everything those require) is offered by one of the
   repos repository.jgrice points at, or by Kodi's official repo, in a new enough version.
2. Every POV setting the packs write still exists in the POV that kodifitzwell serves.
3. Every POV menu/widget path in the home screen and pack code still exists in that POV.
4. The pack's edits to POV and Arctic Horizon 2 still fit their current versions, and the skin
   still has the icons and options the packs use.
5. With --live: what devices download (GitHub raw and Pages) is what docs/ holds.

Run: python tools/check_upstream.py   (exit code 1 and a report when something is missing)
The daily GitHub Action runs this and opens an issue on failure. Nothing is mirrored.
"""
import gzip
import io
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
SKIN = "skin.arctic.horizon.2"
sys.path.insert(0, str(ROOT / "tests"))
OFFICIAL = "https://mirrors.kodi.tv/addons/omega/addons.xml.gz"
CORE = ("xbmc.", "kodi.")  # provided by Kodi itself
BUNDLED = {"script.module.pil"}  # binary module Kodi builds ship (tools/depends/target/pythonmodule-pil)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "kodi-repo-watchdog"})
    for attempt in range(3):  # a hiccup shouldn't open an issue
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    return gzip.decompress(data) if url.endswith(".gz") else data


def repo_dirs():
    """(addons.xml url, datadir url) for each upstream <dir> in repository.jgrice (not our own)."""
    root = ET.fromstring((SRC / "repository.jgrice" / "addon.xml").read_bytes())
    for d in root.iter("dir"):
        info, datadir = d.findtext("info"), d.findtext("datadir")
        if "{SITE_URL}" not in info:
            yield info, datadir


def index_addons(xml_bytes, datadir, index):
    for a in ET.fromstring(xml_bytes).iter("addon"):
        aid = a.get("id")
        if aid and aid not in index:
            reqs = [(i.get("addon"), i.get("version")) for i in a.iter("import") if i.get("optional") != "true"]
            index[aid] = {"version": a.get("version"), "requires": reqs, "datadir": datadir}


def numbers(version):
    """'0.8.30~omega' -> (0, 8, 30): enough to tell a too-old dependency."""
    parts = [int(n) for n in re.findall(r"\d+", re.split(r"[~+]", version or "0")[0])]
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def pack_folders():
    return [p for p in sorted(SRC.iterdir()) if p.name.startswith("script.jgrice.pack.")]


def check_dependencies(index, problems):
    for pack in pack_folders():
        root = ET.fromstring((pack / "addon.xml").read_bytes())
        todo = [(i.get("addon"), i.get("version")) for i in root.iter("import")]
        seen = set()
        while todo:
            aid, wanted = todo.pop()
            if aid.startswith(CORE) or aid in BUNDLED:
                continue
            if aid in index and numbers(index[aid]["version"]) < numbers(wanted):
                problems.append("%s needs %s %s, but the repos only have %s" % (
                    pack.name, aid, wanted, index[aid]["version"]))
            if aid in seen:
                continue
            seen.add(aid)
            if aid not in index:
                problems.append("%s needs %s, which no repo offers any more" % (pack.name, aid))
                continue
            todo += index[aid]["requires"]
        print("ok  %s: %d add-ons resolved" % (pack.name, len(seen)))


def addon_zip(index, aid):
    addon = index[aid]
    url = "%s%s/%s-%s.zip" % (addon["datadir"], aid, aid, addon["version"])
    return addon["version"], zipfile.ZipFile(io.BytesIO(fetch(url)))


def pack_code():
    """The pack's own packlib, loaded on the tests' fake Kodi."""
    import kodi_stub
    kodi = kodi_stub.install()
    import packlib
    kodi.close()
    return packlib


def check_pov(index, problems):
    if "plugin.video.pov" not in index:
        return  # already reported as a missing dependency
    version, z = addon_zip(index, "plugin.video.pov")
    names = z.namelist()
    settings = z.read("plugin.video.pov/resources/settings.xml").decode("utf-8")
    ids = set(re.findall(r'<setting id="([^"]+)"', settings))
    for pack in pack_folders():
        for key in json.loads((pack / "settings.json").read_text())["pov"]:
            if key not in ids:
                problems.append("%s sets POV setting %s, which POV %s no longer has" % (pack.name, key, version))
    packlib = pack_code()
    for _, key in packlib.SERVICES:
        if key not in ids:
            problems.append("POV %s no longer has %s, which tells the pack whether you are signed in" % (version, key))
    movies = z.read("plugin.video.pov/resources/lib/menus/movies.py").decode("utf-8")
    if packlib.patch_unreleased(movies) is None:
        problems.append("the unreleased-movies filter no longer fits POV %s (menus/movies.py changed)" % version)
    code = "\n".join(z.read(n).decode("utf-8", "ignore") for n in names if n.endswith(".py"))
    used = set()
    for f in SRC.rglob("*"):
        if f.is_file() and f.suffix in (".xml", ".py", ".properties"):
            text = f.read_text(encoding="utf-8").replace("&amp;", "&")
            used |= set(re.findall(r"plugin\.video\.pov/\?mode=([\w.]+)(?:&action=(\w+))?", text))
    for mode, action in sorted(used):
        if mode.startswith("navigator."):
            found = re.search(r"def %s\(" % re.escape(mode.split(".", 1)[1]), code)
        else:
            found = re.search(r"['\"]%s['\"]" % re.escape(mode), code)
        if not found:
            problems.append("POV %s has no mode=%s (used by the home screen or pack menu)" % (version, mode))
        if action and action not in code:
            problems.append("POV %s has no list %s (mode=%s)" % (version, action, mode))
    print("ok  POV %s: %d settings and %d paths checked" % (version, len(ids), len(used)))


def check_skin(index, problems):
    if SKIN not in index:
        return
    version, z = addon_zip(index, SKIN)
    names = set(z.namelist())
    xml = "\n".join(z.read(n).decode("utf-8", "ignore") for n in names if n.endswith(".xml"))
    options = set(pack_code().SKIN_BOOLS)
    for pack in pack_folders():
        cfg = json.loads((pack / "settings.json").read_text())
        for section in cfg.get("skin", {}).values():
            options |= set(section)
        for patch in cfg.get("skin_patches", []):
            name = "%s/%s" % (SKIN, patch["file"])
            if name not in names or z.read(name).decode("utf-8").count(patch["find"]) != 1:
                problems.append("%s: the edit to %s no longer fits Arctic Horizon 2 %s" % (
                    pack.name, patch["file"], version))
    for option in sorted(options):
        if option not in xml:
            problems.append("Arctic Horizon 2 %s no longer has the option %s" % (version, option))
    icons = set()
    for f in (SRC / "_shared" / "home").iterdir():
        icons |= set(re.findall(r"special://skin/([^<]+)", f.read_text(encoding="utf-8")))
    for icon in sorted(icons):
        if "%s/%s" % (SKIN, icon) not in names:
            problems.append("Arctic Horizon 2 %s no longer has the icon %s" % (version, icon))
    print("ok  Arctic Horizon 2 %s: %d options and %d icons checked" % (version, len(options), len(icons)))


def check_live(problems):
    """What devices really download. Only right on main, after Pages has published."""
    cfg = json.loads((ROOT / "config.json").read_text())
    docs = ROOT / cfg["output_dir"]
    urls = {cfg["data_url"] + "addons.xml": docs / "addons.xml",
            cfg["data_url"] + "addons.xml.md5": docs / "addons.xml.md5",
            cfg["site_url"]: docs / "index.html"}
    for z in docs.glob("*/*.zip"):
        urls[cfg["data_url"] + z.relative_to(docs).as_posix()] = z
    for z in docs.glob("*.zip"):
        urls[cfg["site_url"] + z.name] = z
    for url, path in urls.items():
        try:
            if fetch(url) != path.read_bytes():
                problems.append("%s isn't serving the current file" % url)
        except OSError as e:
            problems.append("couldn't download %s (%s)" % (url, e))
    print("ok  %d published files checked" % len(urls))


def main():
    index, problems = {}, []
    sources = list(repo_dirs()) + [(OFFICIAL, None)]
    for info, datadir in sources:
        try:
            index_addons(fetch(info), datadir, index)
        except Exception as e:
            problems.append("couldn't read %s (%s)" % (info, e))
    if problems:  # a repo couldn't be read: "missing" would be guesses
        problems.append("dependency check skipped until every repo can be read")
    else:
        check_dependencies(index, problems)
    for name, step in (("POV", check_pov), ("Arctic Horizon 2", check_skin)):
        try:
            step(index, problems)
        except Exception as e:
            problems.append("couldn't check %s (%s: %s)" % (name, type(e).__name__, e))
    if "--live" in sys.argv[1:]:
        check_live(problems)
    if problems:
        print("\nProblems:")
        for p in problems:
            print("- " + p)
        return 1
    print("\nAll upstream checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
