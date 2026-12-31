#!/usr/bin/env python3
"""Build the Kodi repository from src/ into docs/.

Usage:  python build.py           build docs/
        python build.py --check   check docs/ holds what src/ builds (compares contents, so it
                                  doesn't matter which Python or zlib made the zips)
Then commit and push. GitHub Pages serves docs/ at site_url (install page + repo zip);
Kodi reads addons.xml, its checksum and the zips from data_url (raw.githubusercontent.com).
POV and Arctic Horizon 2 are not copied here: repository.jgrice points Kodi
at their own repos.
"""
import hashlib
import json
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CFG = json.loads((ROOT / "config.json").read_text())
SITE = CFG["site_url"].rstrip("/") + "/"
# Kodi on Windows failed to read the checksum from GitHub Pages, so Kodi's data comes
# from raw.githubusercontent.com; Pages only hosts the File manager install page.
DATA = CFG.get("data_url", SITE).rstrip("/") + "/"
OUT = ROOT / CFG["output_dir"]
SRC = ROOT / "src"
SHARED = SRC / "_shared"  # copied into every pack (non-repository add-on)
FIXED_TIME = (2020, 1, 1, 0, 0, 0)  # deterministic zips: no diff when nothing changed




def strip_decl(xml):
    return re.sub(r"<\?xml[^>]*\?>\s*", "", xml).strip()


# ---------- our own add-ons (src/) ----------

def build_own(out):
    entries, repo_zip, pack_zips = [], None, []
    for folder in sorted(p for p in SRC.iterdir() if p.is_dir() and not p.name.startswith("_")):
        xml = (folder / "addon.xml").read_text(encoding="utf-8").replace("{SITE_URL}", DATA)
        root = ET.fromstring(xml.encode("utf-8"))
        aid, ver = root.get("id"), root.get("version")
        dest = out / aid
        dest.mkdir()
        zpath = dest / f"{aid}-{ver}.zip"
        files = [(f, folder) for f in folder.rglob("*")]
        if not aid.startswith("repository.") and SHARED.exists():
            # Shared files, unless the pack has its own file at the same path (pack wins).
            own = {f.relative_to(folder) for f in folder.rglob("*")}
            files += [(f, SHARED) for f in SHARED.rglob("*") if f.relative_to(SHARED) not in own]
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for f, base in sorted(files):
                if f.is_file() and "__pycache__" not in f.parts:
                    info = zipfile.ZipInfo(f"{aid}/{f.relative_to(base).as_posix()}", FIXED_TIME)
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = 0o644 << 16
                    z.writestr(info, xml if f.name == "addon.xml" else f.read_bytes())
        entries.append(strip_decl(xml))
        if aid.startswith("repository."):
            repo_zip = zpath
        else:
            pack_zips.append(zpath)
        print(f"built   {aid} {ver}")
    return entries, repo_zip, pack_zips


def build():
    with tempfile.TemporaryDirectory() as tmp:
        previous = Path(tmp) / "previous"
        if OUT.exists():
            shutil.move(str(OUT), previous)
        else:
            previous.mkdir()
        OUT.mkdir()
        try:
            own, repo_zip, pack_zips = build_own(OUT)
        except BaseException:
            shutil.rmtree(OUT)  # leave the last good build in place on any failure
            shutil.move(str(previous), OUT)
            raise

    addons = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<addons>\n' + \
        "\n".join(own) + "\n</addons>\n"
    # Bytes, not text: on Windows text mode would write CRLF and the checksum wouldn't match.
    (OUT / "addons.xml").write_bytes(addons.encode("utf-8"))
    (OUT / "addons.xml.md5").write_bytes(hashlib.md5(addons.encode("utf-8")).hexdigest().encode())

    # Kodi's File manager browses the Pages site root, so put the repo zip there with a link page.
    # The pack zips go there too, so a device that can't update from the repo can
    # "Install from zip file" the latest pack directly.
    links = []
    for z in [repo_zip] + pack_zips:
        shutil.copy(z, OUT / z.name)
        links.append(f'<a href="{z.name}">{z.name}</a><br>')
    (OUT / "index.html").write_bytes(
        ("<!DOCTYPE html><html><body>\n" + "\n".join(links) + "\n</body></html>\n").encode())
    (OUT / ".nojekyll").write_bytes(b"")
    print(f"site ready in {OUT}  ->  {SITE} (Kodi data from {DATA})")


def contents(root):
    """{path: bytes} for everything under root, with zips opened up."""
    found = {}
    for f in root.rglob("*"):
        if not f.is_file():
            continue
        name = f.relative_to(root).as_posix()
        if f.suffix == ".zip":
            with zipfile.ZipFile(f) as z:
                found.update({f"{name}!{n}": z.read(n) for n in z.namelist()})
        else:
            found[name] = f.read_bytes()
    return found


def check():
    global OUT
    committed, OUT = OUT, Path(tempfile.mkdtemp()) / "docs"
    try:
        build()
        old, new = contents(committed), contents(OUT)
    finally:
        shutil.rmtree(OUT.parent)
    wrong = sorted(n for n in old.keys() | new.keys() if old.get(n) != new.get(n))
    for name in wrong:
        print("docs/ is out of date: " + name)
    if wrong:
        sys.exit("Run python build.py and commit docs/.")
    print("docs/ matches src/")


if __name__ == "__main__":
    check() if sys.argv[1:] == ["--check"] else build()
