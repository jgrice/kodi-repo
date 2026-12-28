"""Pre-load home screen widget artwork while Kodi sits idle.

Kodi only downloads a poster the first time it is drawn, which is what makes widget rows
fill in slowly. While nobody is using Kodi (no playback, no remote presses for a few minutes)
this walks every POV widget on the home screen, which also refreshes POV's own list cache,
and opens each artwork URL through Kodi's image:// handler. That stores the image in
Kodi's texture cache at the device's image size (advancedsettings imageres), so it is
drawn straight from disk later. It stops the moment the remote is used and picks up
again on the next idle spell. A full pass runs at most every REFRESH_HOURS.

Once a week, also while idle, artwork that hasn't been shown for PRUNE_DAYS is removed, since
Kodi never cleans its texture cache and a Fire Stick has little storage.

Once a day, also while idle, add-on updates are installed (see "add-on updates" in packlib.py).
"""
import html
import json
import re
import time
from urllib.parse import quote

import xbmc
import xbmcvfs

import packlib

IDLE_SECONDS = 180          # remote untouched this long counts as idle
REFRESH_HOURS = 6           # widgets change (trending, next episodes) a few times a day
# Only the artwork the widget tiles draw. Fanart and logos load when an item is focused;
# pre-loading them for every item filled storage for little gain.
ART_TYPES = ("poster", "landscape", "thumb")
PRUNE_DAYS = 30             # remove artwork not shown for this long
PRUNE_EVERY_DAYS = 7
STAMP = "special://profile/addon_data/%s/prewarm_last" % packlib.ADDON.getAddonInfo("id")
UPDATE_EVERY_HOURS = 24
UPDATE_STAMP = "special://profile/addon_data/%s/updates_last" % packlib.ADDON.getAddonInfo("id")
PRUNE_STAMP = "special://profile/addon_data/%s/prune_last" % packlib.ADDON.getAddonInfo("id")
WIDGET_PATH = re.compile(r'plugin://plugin\.video\.pov/[^"\'<\]]+')


def log(msg):
    xbmc.log("[Justin's Pack] prewarm: %s" % msg, xbmc.LOGINFO)


def widget_paths():
    """POV paths of the widgets on this device's home screen (whatever layout is installed)."""
    paths = []
    root = packlib.SHORTCUTS_DATA
    _, files = xbmcvfs.listdir(root)
    for name in sorted(files):
        if not name.startswith(packlib.SKIN) or not (name.endswith("-1.DATA.xml") or name.endswith(".properties")):
            continue
        f = xbmcvfs.File(root + name)
        text = html.unescape(f.read())
        f.close()
        for path in WIDGET_PATH.findall(text):
            if path not in paths:
                paths.append(path)
    return paths


def is_idle():
    return xbmc.getGlobalIdleTime() >= IDLE_SECONDS and not xbmc.getCondVisibility("Player.HasMedia")


def last_run(stamp=STAMP):
    try:
        f = xbmcvfs.File(stamp)
        value = float(f.read() or 0)
        f.close()
        return value
    except Exception:
        return 0.0


def mark_run(stamp=STAMP):
    f = xbmcvfs.File(stamp, "w")
    f.write(str(time.time()))
    f.close()


def cache_image(url):
    """Opening image://<url>/ makes Kodi download and cache the texture if it isn't cached.
    JSON-RPC usually hands art back already wrapped as image://...; plain URLs get wrapped."""
    if not url:
        return
    if not url.startswith("image://"):
        if not url.startswith(("http://", "https://")):
            return
        url = "image://%s/" % quote(url, safe="")
    elif "http" not in url:
        return  # local skin/add-on images, nothing to download
    f = xbmcvfs.File(url)
    try:
        f.readBytes(1)
    finally:
        f.close()


def run_pass(monitor):
    """One pass over all widgets. Returns False if interrupted (user came back or Kodi closing)."""
    paths = widget_paths()
    log("starting, %d widgets" % len(paths))
    done = 0
    for path in paths:
        if monitor.abortRequested() or not is_idle():
            return False
        result = packlib.jsonrpc("Files.GetDirectory", directory=path, media="video", properties=["art"])
        for item in result.get("result", {}).get("files") or []:
            art = item.get("art") or {}
            for kind in ART_TYPES:
                if monitor.abortRequested() or not is_idle():
                    log("paused after %d images (Kodi in use)" % done)
                    return False
                try:
                    cache_image(art.get(kind))
                    done += 1
                except Exception:
                    pass
                monitor.waitForAbort(0.05)  # keep the stick responsive
    log("finished, %d images checked" % done)
    return True


def loop(monitor):
    """Runs for the life of the service: reload the home screen after a POV update; when idle,
    install updates, then pre-load artwork."""
    while not monitor.abortRequested():
        packlib.reload_after_update()
        if (is_idle() and time.time() - last_run(UPDATE_STAMP) > UPDATE_EVERY_HOURS * 3600
                and packlib.updates_wanted()):
            mark_run(UPDATE_STAMP)  # first: a pack update restarts this service
            packlib.install_updates(monitor, min_wait=60, quiet=60, limit=900)
            packlib.reload_after_update()
        if is_idle() and time.time() - last_run(PRUNE_STAMP) > PRUNE_EVERY_DAYS * 86400:
            packlib.prune_textures(days=PRUNE_DAYS, keep_going=lambda: is_idle() and not monitor.abortRequested())
            if is_idle():  # finished without being interrupted
                mark_run(PRUNE_STAMP)
        if is_idle() and time.time() - last_run() > REFRESH_HOURS * 3600:
            if run_pass(monitor):
                mark_run()
        if monitor.waitForAbort(10):
            break
