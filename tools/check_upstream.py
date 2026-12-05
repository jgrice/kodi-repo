#!/usr/bin/env python3
"""Upstream watchdog: checks that what the packs depend on still exists upstream.

1. Every add-on the packs require (and everything those require) is offered by one of the
   repos repository.jgrice points at, or by Kodi's official repo.
2. Every POV setting the packs write still exists in the POV that kodifitzwell serves.
3. Every POV menu/widget path in the home screen and pack code still exists in that POV.

Run: python tools/check_upstream.py   (exit code 1 and a report when something is missing)
The weekly GitHub Action runs this and opens an issue on failure. Nothing is mirrored.
"""
import gzip
import io
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
OFFICIAL = "https://mirrors.kodi.tv/addons/omega/addons.xml.gz"
CORE = ("xbmc.", "kodi.")  # provided by Kodi itself
BUNDLED = {"script.module.pil"}  # binary module Kodi builds ship (tools/depends/target/pythonmodule-pil)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "kodi-repo-watchdog"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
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
            reqs = [i.get("addon") for i in a.iter("import") if i.get("optional") != "true"]
            index[aid] = {"version": a.get("version"), "requires": reqs, "datadir": datadir}


def pack_folders():
    return [p for p in sorted(SRC.iterdir()) if p.name.startswith("script.jgrice.pack.")]


def check_dependencies(index, problems):
    for pack in pack_folders():
        root = ET.fromstring((pack / "addon.xml").read_bytes())
        todo = [i.get("addon") for i in root.iter("import")]
        seen = set()
        while todo:
            aid = todo.pop()
            if aid in seen or aid.startswith(CORE) or aid in BUNDLED:
                continue
            seen.add(aid)
            if aid not in index:
                problems.append("%s needs %s, which no repo offers any more" % (pack.name, aid))
                continue
            todo += index[aid]["requires"]
        print("ok  %s: %d add-ons resolved" % (pack.name, len(seen)))


def pov_source(index):
    pov = index["plugin.video.pov"]
    url = "%splugin.video.pov/plugin.video.pov-%s.zip" % (pov["datadir"], pov["version"])
    return pov["version"], zipfile.ZipFile(io.BytesIO(fetch(url)))


def check_pov(index, problems):
    if "plugin.video.pov" not in index:
        return  # already reported as a missing dependency
    version, z = pov_source(index)
    names = z.namelist()
    settings = z.read("plugin.video.pov/resources/settings.xml").decode("utf-8")
    ids = set(re.findall(r'<setting id="([^"]+)"', settings))
    for pack in pack_folders():
        for key in json.loads((pack / "settings.json").read_text())["pov"]:
            if key not in ids:
                problems.append("%s sets POV setting %s, which POV %s no longer has" % (pack.name, key, version))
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
    try:
        check_pov(index, problems)
    except Exception as e:
        problems.append("couldn't check POV (%s)" % e)
    if problems:
        print("\nProblems:")
        for p in problems:
            print("- " + p)
        return 1
    print("\nAll upstream checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
