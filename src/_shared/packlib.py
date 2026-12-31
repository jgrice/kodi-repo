"""Justin's Pack shared code: device setup, home layout, sign-in.

settings.json in each pack folder describes the device profile:
  label             shown in prompts ("Fire Stick", "PC")
  cache_by_ram      pick filecache.memorysize from the device's RAM (Fire Stick)
  settings          Kodi settings (Kodi 21 ids), applied via JSON-RPC
  optional_settings Kodi settings to try; failures are only logged (may be hidden on some builds)
  pov               POV add-on settings (non-secret only)
  disable_addons    add-ons to turn off (e.g. version check, useless on Android)
  advancedsettings  written to userdata/advancedsettings.xml if none exists yet
  alternatives      fallback values for settings whose valid values vary by Kodi build

The home screen layout (Arctic Horizon 2 menus and widget rows pointing at POV)
comes from the home/ folder and is copied into Skin Shortcuts' data folder.
"""
import hashlib
import json
import os
import secrets
import socket
import time
import traceback

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

ADDON = xbmcaddon.Addon()
NAME = ADDON.getAddonInfo("name")
PATH = xbmcvfs.translatePath(ADDON.getAddonInfo("path"))
SKIN = "skin.arctic.horizon.2"
SHORTCUTS_DATA = "special://profile/addon_data/script.skinshortcuts/"


def jsonrpc(method, **params):
    req = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    return json.loads(xbmc.executeJSONRPC(json.dumps(req)))


def load_config():
    with open(os.path.join(PATH, "settings.json"), encoding="utf-8") as f:
        return json.load(f)


# ---------- files ----------

def read_text(path):
    """A file's text, or None if it is missing or unreadable. Line endings are kept."""
    try:
        with open(xbmcvfs.translatePath(path), encoding="utf-8", newline="") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def write_text(path, text):
    """Replace a file in one step: write a temporary copy, then swap it in. If the power is cut or
    storage is full, the old file is still whole (a half-written POV file would break POV).
    Creates the folder if needed. Returns True when the file was written."""
    real = xbmcvfs.translatePath(path)
    temp = real + ".jgp-tmp"
    try:
        os.makedirs(os.path.dirname(real), exist_ok=True)
        with open(temp, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, real)
        return True
    except OSError as e:
        log("couldn't write %s (%s)" % (path, e))
        try:
            os.remove(temp)
        except OSError:
            pass
        return False


def guarded(step, *args, **kwargs):
    """Run one service step. If it fails, log it and carry on: the service is what installs updates,
    so one bad step must never stop it (the fix could then never arrive). Returns None on failure."""
    try:
        return step(*args, **kwargs)
    except Exception:
        xbmc.log("[Justin's Pack] %s failed:\n%s" % (getattr(step, "__name__", step), traceback.format_exc()),
                 xbmc.LOGERROR)
        return None


def total_ram_mb():
    """Total RAM from Kodi, e.g. '1888MB' -> 1888. 0 if unknown."""
    label = xbmc.getInfoLabel("System.Memory(total)")
    digits = "".join(c for c in label if c.isdigit())
    return int(digits) if digits else 0


def cache_size_for_ram(ram_mb):
    if ram_mb and ram_mb <= 1200:   # 1 GB sticks (Lite, 3rd gen, older 4K)
        return 64
    if ram_mb and ram_mb <= 2400:   # 1.5-2 GB (4K Max, Cube)
        return 128
    return 256


def device_settings(cfg):
    settings = dict(cfg.get("settings", {}))
    if cfg.get("cache_by_ram"):
        settings["filecache.memorysize"] = cache_size_for_ram(total_ram_mb())
    return settings


def set_kodi_setting(key, value, alternatives):
    for candidate in [value] + alternatives.get(key, []):
        if jsonrpc("Settings.SetSettingValue", setting=key, value=candidate).get("result") is True:
            return True
    return False


def log(msg):
    xbmc.log("[Justin's Pack] %s" % msg, xbmc.LOGINFO)


def get_kodi_setting(key):
    return jsonrpc("Settings.GetSettingValue", setting=key).get("result", {}).get("value")


def apply_settings(cfg):
    """Apply Kodi, POV and add-on settings. Returns a list of things that failed."""
    failed = []
    alternatives = cfg.get("alternatives", {})
    for key, value in device_settings(cfg).items():
        if not set_kodi_setting(key, value, alternatives):
            failed.append(key)
    for key, value in cfg.get("optional_settings", {}).items():
        if not set_kodi_setting(key, value, alternatives):
            log("optional setting %s not available on this device" % key)
    pov = cfg.get("pov", {})
    if pov:
        try:
            addon = xbmcaddon.Addon("plugin.video.pov")
            for key, value in pov.items():
                addon.setSetting(key, str(value))
        except RuntimeError:
            failed.append("POV settings (POV not installed)")
    for addon_id in cfg.get("disable_addons", []):
        jsonrpc("Addons.SetAddonEnabled", addonid=addon_id, enabled=False)
    ensure_pov_fast_mode()
    ensure_pov_hides_unreleased()
    ensure_skin_patches(cfg)
    write_keymap(cfg)
    secure_webserver()
    return failed


KEYMAP_PATH = "special://profile/keymaps/jgrice-pack.xml"


def write_keymap(cfg):
    """The pack's remote-control keymap (Fire Stick: long-press Select = context menu).
    Lives in its own file, so it never clashes with other keymaps; removed if the profile drops it."""
    content = cfg.get("keymap")
    if not content:
        if xbmcvfs.exists(KEYMAP_PATH):
            xbmcvfs.delete(KEYMAP_PATH)
            xbmc.executebuiltin("Action(reloadkeymaps)")
        return
    write_text(KEYMAP_PATH, content)
    xbmc.executebuiltin("Action(reloadkeymaps)")


POV_ADDON_XML = "special://home/addons/plugin.video.pov/addon.xml"


def ensure_pov_fast_mode():
    """POV's 'reuse language invoker' keeps it loaded between screens (much faster menus).
    POV ships with it on; this turns it back on if it was switched off. Takes effect after a restart.
    Returns True if it had to be changed."""
    text = read_text(POV_ADDON_XML) or ""
    if "<reuselanguageinvoker>false</reuselanguageinvoker>" not in text:
        return False
    if not write_text(POV_ADDON_XML, text.replace("<reuselanguageinvoker>false</reuselanguageinvoker>",
                                                  "<reuselanguageinvoker>true</reuselanguageinvoker>")):
        return False
    try:
        xbmcaddon.Addon("plugin.video.pov").setSetting("reuse_language_invoker", "true")
    except RuntimeError:
        pass
    return True


POV_MOVIES_PY = "special://home/addons/plugin.video.pov/resources/lib/menus/movies.py"
UNRELEASED_TAG = "# Justin's Pack: hide unreleased movies"  # on every line the pack adds
UNRELEASED_MARK = UNRELEASED_TAG + " v2"
UNRELEASED_ANCHOR = "\t\t\tif not meta or meta_get('blank_entry', False): return\n"
# POV keeps TMDb's status under meta['extra_info']; premiered is the release date (YYYY-MM-DD).
UNRELEASED_LINE = ("\t\t\tif self.action in JGP_HIDE_UNRELEASED_IN and (meta_get('extra_info') or {}).get('status') "
                   "in JGP_UNRELEASED or self.action in JGP_HIDE_UNRELEASED_IN and "
                   "(meta_get('premiered') or '') > str(self.current_date)[:10]: return  %s\n" % UNRELEASED_MARK)
# Browse lists only. Coming Soon, search, collections and your own lists (watchlist,
# Trakt/TMDb/MDBList lists, favorites, continue watching) still show unreleased movies.
UNRELEASED_TAIL = """

%s: not out yet (TMDb status, or release date after today) in these browse lists.
JGP_UNRELEASED = ('Rumored', 'Planned', 'In Production', 'Post Production')
JGP_HIDE_UNRELEASED_IN = (
\t'tmdb_movies_trending', 'tmdb_movies_popular', 'tmdb_movies_latest_releases', 'tmdb_movies_premieres',
\t'tmdb_movies_blockbusters', 'tmdb_moviesanime_popular', 'tmdb_moviesanime_latest_releases',
\t'trakt_movies_trending', 'trakt_movies_trending_recent', 'trakt_movies_most_watched',
\t'trakt_moviesanime_trending', 'trakt_moviesanime_most_watched',
\t'tmdb_movies_similar', 'tmdb_movies_recommendations', 'tmdb_movies_genres', 'tmdb_moviesanime_genres',
\t'tmdb_movies_networks', 'tmdb_movies_year', 'tmdb_moviesanime_year', 'tmdb_movies_discover', 'tmdb_media_discover')
""" % UNRELEASED_MARK


def strip_unreleased_patch(text):
    """Remove what an earlier pack version added (so a newer filter can replace it)."""
    tail = text.find("\n\n" + UNRELEASED_TAG)
    if tail >= 0:
        text = text[:tail] + "\n"
    return "".join(l for l in text.splitlines(True) if UNRELEASED_TAG not in l)


def patch_unreleased(text):
    """POV's movies.py with the unreleased-movies filter added, or None if this POV version has
    changed too much for it. The result is compiled first, so POV never gets a file it can't load.
    tools/check_upstream.py runs this against the current POV."""
    text = strip_unreleased_patch(text)
    if text.count(UNRELEASED_ANCHOR) != 1:
        return None
    text = text.replace(UNRELEASED_ANCHOR, UNRELEASED_ANCHOR + UNRELEASED_LINE).rstrip("\n") + UNRELEASED_TAIL
    try:
        compile(text, "movies.py", "exec")
    except (SyntaxError, ValueError):
        return None
    return text


def ensure_pov_hides_unreleased():
    """POV has no setting to hide unreleased movies, so add a line to its movie lists:
    skip a movie whose TMDb status is Rumored / Planned / In Production / Post Production,
    or whose release date is after today. A POV update replaces the file, so this runs
    again at every Kodi start (takes effect at the next start, since POV stays loaded).
    If POV's code changed and the line it hooks into is gone, nothing is touched.
    Returns True if POV's file was changed."""
    text = read_text(POV_MOVIES_PY)
    if text is None or UNRELEASED_MARK in text:
        return False
    text = patch_unreleased(text)
    if text is None:
        log("POV movie lists changed; can't hide unreleased movies with this POV version")
        return False
    if not write_text(POV_MOVIES_PY, text):
        return False
    log("POV now hides unreleased movies in browse lists")
    return True


SKIN_HOME = "special://home/addons/%s/" % SKIN


def ensure_skin_patches(cfg=None):
    """The profile's "skin_patches": small text edits to Arctic Horizon 2's files (PC: home rows
    scroll sideways when the mouse hovers the last poster). A skin update replaces the files,
    so this runs at every Kodi start. An edit whose text isn't found (skin changed) is skipped.
    Returns True if a file was changed (the skin must reload to see it)."""
    changed = False
    for patch in (cfg or load_config()).get("skin_patches", []):
        path = SKIN_HOME + patch["file"]
        text = read_text(path)
        if text is None:
            continue
        if text.count(patch["find"]) != 1:
            if patch["replace"] not in text:
                log("skin patch for %s no longer matches this skin version" % patch["file"])
            continue
        if write_text(path, text.replace(patch["find"], patch["replace"])):
            log("patched skin file %s" % patch["file"])
            changed = True
    return changed


ADVANCED_MARK = "<!-- managed by Justin's Pack -->"


def write_advancedsettings(cfg):
    """Returns True if advancedsettings.xml was written or changed (needs a Kodi restart).
    Never touches a file the pack didn't write (no marker line)."""
    content = cfg.get("advancedsettings")
    path = "special://profile/advancedsettings.xml"
    if not content:
        return False
    content = ADVANCED_MARK + "\n" + content
    if xbmcvfs.exists(path):
        current = read_text(path)
        if current is None:  # there, but unreadable: not ours to replace
            return False
        pack_written = ADVANCED_MARK in current or "<imageres>540</imageres>" in current  # 1.x files had no marker
        if current.replace(ADVANCED_MARK + "\n", "") == cfg["advancedsettings"] or not pack_written:
            return False
    return write_text(path, content)


def install_home_layout():
    """Copy the POV home layout into Skin Shortcuts and force it to rebuild menus."""
    src = os.path.join(PATH, "home")
    pack_id = ADDON.getAddonInfo("id")
    names = os.listdir(src)
    written = True
    for name in names:
        with open(os.path.join(src, name), encoding="utf-8") as f:
            text = f.read().replace("{PACK_ID}", pack_id)  # the home item that opens this pack's menu
        written = write_text(SHORTCUTS_DATA + name, text) and written
    # Then drop menu/row files from earlier pack versions so removed rows don't linger.
    _, existing = xbmcvfs.listdir(SHORTCUTS_DATA)
    for name in existing:
        if name.startswith(SKIN + "-") and name.endswith(".DATA.xml") and name not in names:
            xbmcvfs.delete(SHORTCUTS_DATA + name)
    # Deleting the hash makes Skin Shortcuts rebuild the menus on next home screen load.
    xbmcvfs.delete(SHORTCUTS_DATA + SKIN + ".hash")
    if written:
        write_text(HOME_MARKER, home_layout_hash())
        write_text(HOME_FILES_MARKER, home_files_hash())


HOME_MARKER = "special://profile/addon_data/%s/home_layout" % ADDON.getAddonInfo("id")


# Fingerprint of the home menu files on the device as the pack wrote them.
HOME_FILES_MARKER = "special://profile/addon_data/%s/home_files" % ADDON.getAddonInfo("id")


def home_files_hash():
    """Fingerprint of the home menu files on this device now."""
    _, names = xbmcvfs.listdir(SHORTCUTS_DATA)
    h = hashlib.sha1()
    for name in sorted(names):
        if name.startswith(SKIN) and name.endswith((".DATA.xml", ".properties")):
            h.update((name + "\0" + (read_text(SHORTCUTS_DATA + name) or "")).encode("utf-8"))
    return h.hexdigest()


def home_edited():
    """True if the home menu was changed by hand since the pack wrote it, or if that isn't known
    (set up before pack 2.1.0)."""
    return read_text(HOME_FILES_MARKER) != home_files_hash()


def note_home_files():
    """Devices set up before 2.1.0 have no fingerprint. Record one if their files are still exactly
    this version's, so later updates know nobody changed them."""
    if read_text(HOME_FILES_MARKER) is not None or home_layout_changed():
        return
    src = os.path.join(PATH, "home")
    for name in os.listdir(src):
        with open(os.path.join(src, name), encoding="utf-8") as f:
            if read_text(SHORTCUTS_DATA + name) != f.read().replace("{PACK_ID}", ADDON.getAddonInfo("id")):
                return
    write_text(HOME_FILES_MARKER, home_files_hash())


def home_layout_hash():
    """Fingerprint of this pack version's home layout files."""
    src = os.path.join(PATH, "home")
    h = hashlib.sha1()
    for name in sorted(os.listdir(src)):
        with open(os.path.join(src, name), "rb") as f:
            h.update(name.encode() + b"\0" + f.read())
    return h.hexdigest()


def home_layout_changed():
    """True if this device's home screen came from an older layout (new or changed rows)."""
    return (read_text(HOME_MARKER) or "").strip() != home_layout_hash()


def reload_home():
    xbmcgui.Dialog().notification(NAME, "Home screen updated. Reloading the skin...", xbmcgui.NOTIFICATION_INFO, 4000)
    if switch_to_skin() and wait_for_skin():
        apply_skin_settings()


# Arctic Horizon 2 skin options set on every device. Home.DisableSearchMenu hides the
# skin's own search icon, since the home menu has POV's Search.
SKIN_BOOLS = ("Home.DisableSearchMenu",)
# View for POV's folder menus (content "none"): 501 = Square List, names in a list with a small icon
# (Square Wall's tiles all had the same icon). Lists of movies and shows keep their poster views.
# Stored per plugin by script.skinvariables, so other add-ons keep the skin default.
POV_FOLDER_VIEW = "501"
VIEWTYPES_FILE = "special://profile/addon_data/script.skinvariables/%s-viewtypes.json" % SKIN


def read_viewtypes():
    """Skin Variables' saved views for Arctic Horizon 2, or None until the skin has made the file.
    A damaged file counts as empty, so it gets rewritten."""
    text = read_text(VIEWTYPES_FILE)
    if text is None:
        return None
    try:
        data = json.loads(text or "{}")
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def set_pov_folder_view():
    """Give POV's folder menus their own view. Returns True when it is in place.
    Writes Skin Variables' file directly (its own 'pick a view' call errors when given
    a view id), then has it rebuild the skin's view rules, which reloads the skin once."""
    data = read_viewtypes()
    if data is None:
        return False
    views = data.get("plugin.video.pov")
    if not isinstance(views, dict):
        views = data["plugin.video.pov"] = {}
    if views.get("none") == POV_FOLDER_VIEW:
        return True
    views["none"] = POV_FOLDER_VIEW
    if not write_text(VIEWTYPES_FILE, json.dumps(data)):
        return False
    xbmc.executebuiltin("RunScript(script.skinvariables,action=buildviews,force=True)")
    return True


SKIN_MARKER = "special://profile/addon_data/%s/skin_applied" % ADDON.getAddonInfo("id")


def apply_skin_profile(cfg):
    """The pack's "skin" section (Fire Stick: lighter backgrounds). Applied once per pack
    version, so changes made by hand in the skin settings stick until the next update."""
    if (read_text(SKIN_MARKER) or "").strip() == VERSION:
        return
    skin = cfg.get("skin", {})
    for name, value in skin.get("strings", {}).items():
        xbmc.executebuiltin("Skin.SetString(%s,%s)" % (name, value))
    for name, on in skin.get("bools", {}).items():
        xbmc.executebuiltin("Skin.SetBool(%s)" % name if on else "Skin.Reset(%s)" % name)
    write_text(SKIN_MARKER, VERSION)


def apply_skin_settings():
    """Skin settings only take while Arctic Horizon 2 is the active skin; returns True once set."""
    if xbmc.getSkinDir() != SKIN:
        return False
    for name in SKIN_BOOLS:
        if not xbmc.getCondVisibility("Skin.HasSetting(%s)" % name):
            xbmc.executebuiltin("Skin.SetBool(%s)" % name)
    apply_skin_profile(load_config())
    return set_pov_folder_view()


REQUIRED_ADDONS = ("plugin.video.pov", SKIN, "script.skinshortcuts", "script.skinvariables")
BUSY = ("System.HasActiveModalDialog | Window.IsActive(busydialog) | Window.IsActive(busydialognocancel) "
        "| Window.IsVisible(extendedprogressdialog) | Window.IsVisible(Custom_1198_Startup.xml)")


def missing_addons():
    return [a for a in REQUIRED_ADDONS if not xbmc.getCondVisibility("System.HasAddon(%s)" % a)]


def enable_required_addons():
    """Turn on required add-ons that are installed but switched off (System.HasAddon counts those as there)."""
    for addon_id in REQUIRED_ADDONS:
        if (xbmc.getCondVisibility("System.HasAddon(%s)" % addon_id)
                and not xbmc.getCondVisibility("System.AddonIsEnabled(%s)" % addon_id)):
            jsonrpc("Addons.SetAddonEnabled", addonid=addon_id, enabled=True)
            log("turned %s back on" % addon_id)


def wait_until(condition, seconds_quiet=3, timeout=600):
    """Wait until condition() holds and Kodi shows nothing busy for seconds_quiet in a row.
    Returns False on timeout or when Kodi is closing."""
    monitor = xbmc.Monitor()
    quiet = waited = 0
    while waited < timeout * 2:
        ok = condition() and not xbmc.getCondVisibility(BUSY)
        quiet = quiet + 1 if ok else 0
        if quiet >= seconds_quiet * 2:
            return True
        if monitor.waitForAbort(0.5):
            return False
        waited += 1
    return False


def wait_for_addons(timeout=900):
    """First install: Kodi is still downloading POV, the skin and their helpers. Wait for all of them."""
    return wait_until(lambda: not missing_addons(), seconds_quiet=5, timeout=timeout)


def skin_ready():
    return xbmc.getSkinDir() == SKIN and xbmc.getCondVisibility("Window.IsActive(home)")


def wait_for_skin(timeout=240):
    """Arctic Horizon 2 is active, on the home screen, and done with its first-start build/reload."""
    return wait_until(skin_ready, seconds_quiet=5, timeout=timeout)


def switch_to_skin():
    """Make Arctic Horizon 2 the skin (no-op reload if it already is). Returns False if Kodi refused."""
    if xbmc.getSkinDir() == SKIN:
        xbmc.executebuiltin("ReloadSkin()")
        return True
    return jsonrpc("Settings.SetSettingValue", setting="lookandfeel.skin", value=SKIN).get("result") is True


def set_up_device(confirm=True):
    """Full setup, in an order where nothing reloads the skin while a prompt is on screen:
    settings, home layout, switch skin, wait for it, skin options (may reload once), wait again."""
    cfg = load_config()
    dialog = xbmcgui.Dialog()
    if confirm and not dialog.yesno(NAME, f"Set up this {cfg['label']}?\n"
                        "Applies the settings, installs the POV home screen "
                        "and switches to Arctic Horizon 2. Replaces any custom home menu."):
        return False
    # No progress bar of our own yet: wait_for_addons() waits until no progress bar is showing.
    if missing_addons():
        dialog.notification(NAME, "Waiting for Kodi to finish installing add-ons...", xbmcgui.NOTIFICATION_INFO, 8000)
    if missing_addons() and not wait_for_addons(timeout=300) and missing_addons():
        dialog.ok(NAME, "Some add-ons are still missing: %s.\n"
                        "Let Kodi finish installing (or install Justin's Pack again), then run "
                        "Settings > Set up this device." % ", ".join(missing_addons()))
        return False
    enable_required_addons()
    progress = xbmcgui.DialogProgressBG()
    progress.create(NAME, "Setting up: applying settings...")
    failed = apply_settings(cfg)
    needs_restart = write_advancedsettings(cfg)
    progress.update(45, NAME, "Setting up: installing the home screen...")
    install_home_layout()
    mark_setup_done()
    progress.update(60, NAME, "Setting up: switching to Arctic Horizon 2...")
    progress.close()
    switched = switch_to_skin()
    if not switched or not wait_for_skin():
        dialog.ok(NAME, "Couldn't switch to Arctic Horizon 2.\n"
                        "Pick it under Kodi settings > Interface > Skin, then run Settings > Reset home screen.")
        return True
    apply_skin_settings()  # may rebuild the skin's views and reload once
    xbmc.Monitor().waitForAbort(2)
    wait_for_skin()
    if failed:
        dialog.ok(NAME, "Setup finished, but these settings could not be set:\n" + ", ".join(failed))
    if needs_restart:
        write_text(RESTART_MARKER, "1")
    return True


RESTART_MARKER = "special://profile/addon_data/%s/restart_needed" % ADDON.getAddonInfo("id")


def finish_with_restart_notice():
    """Ask for the one restart last, after sign-in, so it doesn't cut the flow short."""
    if xbmcvfs.exists(RESTART_MARKER):
        xbmcvfs.delete(RESTART_MARKER)
        xbmcgui.Dialog().ok(NAME, "All done. Restart Kodi once to finish setup "
                                  "(smaller artwork for faster scrolling).")


def reset_home():
    if not xbmcgui.Dialog().yesno(NAME, "Reset the home screen to Justin's POV layout?\n"
                                  "Any changes you made to the home menu will be replaced."):
        return
    install_home_layout()
    reload_home()


def run_and_wait(builtin):
    """Run a builtin that opens a dialog (add-on settings, a list) and wait until it closes,
    so a menu shown afterwards doesn't land on top of it."""
    xbmc.executebuiltin(builtin)
    monitor = xbmc.Monitor()
    for _ in range(20):  # up to 10 s for the dialog to appear
        if xbmc.getCondVisibility("System.HasActiveModalDialog") or monitor.abortRequested():
            break
        monitor.waitForAbort(0.5)
    wait_for_quiet(1)


def open_pov_settings():
    """POV's settings dialog (a normal Kodi settings window)."""
    run_and_wait("Addon.OpenSettings(plugin.video.pov)")


def open_pov_menu():
    """POV's own main menu, for anything the home screen doesn't cover (its lists, tools, view modes)."""
    xbmc.executebuiltin('ActivateWindow(Videos,"plugin://plugin.video.pov/?mode=navigator.main",return)')


def open_kodi_settings():
    xbmc.executebuiltin("ActivateWindow(Settings)")


SEARCHES = (
    ("Movies", "movie"),
    ("TV shows", "tvshow"),
    ("People", "people"),
    ("Collections", "tmdb_collections"),
)


def search():
    """Search on the home bar: pick what to search, type it, see results. Recent searches
    are in the Search tab's Browse row."""
    choice = xbmcgui.Dialog().select("Search", [label for label, _ in SEARCHES])
    if choice < 0:
        return
    xbmc.executebuiltin("RunPlugin(plugin://plugin.video.pov/?mode=get_search_term&search_type=%s)"
                        % SEARCHES[choice][1])


SERVICES = (("TorBox", "tb.token"), ("Trakt", "trakt.token"))


def signed_in():
    """Which of TorBox / Trakt POV has a token for (read fresh each time)."""
    try:
        pov = xbmcaddon.Addon("plugin.video.pov")
    except RuntimeError:  # POV not installed (yet)
        return {name: False for name, _ in SERVICES}
    return {name: bool(pov.getSetting(key)) for name, key in SERVICES}


def run_my_services():
    """Open POV's My Services list and wait until its dialogs (list, QR code, notices) close.
    POV handles one service per opening, so sign_in() calls this once per service."""
    xbmc.executebuiltin("RunPlugin(plugin://plugin.video.pov/?mode=myservices)")
    monitor = xbmc.Monitor()
    for _ in range(40):  # up to 20 s for the list to appear
        if xbmc.getCondVisibility("System.HasActiveModalDialog") or monitor.abortRequested():
            break
        monitor.waitForAbort(0.5)
    wait_for_quiet(4)


def sign_in():
    """Walk through TorBox and Trakt in turn, reopening POV's list until both are signed in.
    Picking an already-signed-in service in the list signs it out (for a stick you give away)."""
    run_my_services()
    while True:
        status = signed_in()
        missing = [name for name, ok in status.items() if not ok]
        if not missing:
            xbmcgui.Dialog().notification(NAME, "TorBox and Trakt are signed in", xbmcgui.NOTIFICATION_INFO, 4000)
            return
        done = [name for name, ok in status.items() if ok]
        text = ("%s is signed in. " % " and ".join(done) if done else "") + \
            "Sign in to %s now?\nPick it in the list, then scan the QR code with your phone." % " and ".join(missing)
        if not xbmcgui.Dialog().yesno(NAME, text, nolabel="Later", yeslabel="Sign in"):
            return
        run_my_services()


FIRST_RUN_MARKER = "special://profile/addon_data/%s/setup_done" % ADDON.getAddonInfo("id")


VERSION = ADDON.getAddonInfo("version")


def mark_setup_done():
    """Record which pack version's settings this device has."""
    write_text(FIRST_RUN_MARKER, VERSION)


def applied_version():
    text = read_text(FIRST_RUN_MARKER)
    return None if text is None else text.strip()


def setup_done():
    return xbmcvfs.exists(FIRST_RUN_MARKER)


REPO_ADDONS_XML = "https://raw.githubusercontent.com/jgrice/kodi-repo/main/docs/addons.xml"


def _vtuple(v):
    return tuple(int(x) if x.isdigit() else 0 for x in str(v).split("."))


def latest_pack_version():
    """The pack version the repo is serving right now, or None if it can't be reached."""
    import re
    from urllib.request import urlopen
    try:  # the query string skips GitHub's 5-minute CDN cache
        with urlopen("%s?t=%d" % (REPO_ADDONS_XML, time.time()), timeout=15) as r:
            text = r.read().decode("utf-8")
    except Exception:
        return None
    m = re.search(r'<addon id="%s"[^>]*version="([^"]+)"' % re.escape(ADDON.getAddonInfo("id")), text)
    return m.group(1) if m else None


def installed_pack_version():
    res = jsonrpc("Addons.GetAddonDetails", addonid=ADDON.getAddonInfo("id"), properties=["version"])
    return res.get("result", {}).get("addon", {}).get("version") or VERSION


KODI_BUSY = "Window.IsVisible(extendedprogressdialog) | Window.IsActive(busydialog) | Window.IsActive(busydialognocancel)"

# ---------- add-on updates ----------
# Kodi checks its repositories right after it starts. When it also installs what it finds, POV is
# swapped out while the home rows are loading from it: every row fails and stays empty, and Kodi asks
# to install the "missing" POV. So Kodi only notifies, and the pack installs updates at a quiet moment
# (idle, or Settings > Check for updates), then reloads the home screen if POV or the skin changed.
UPDATE_MODE = "general.addonupdates"
INSTALL_UPDATES, NOTIFY_ONLY, NEVER_CHECK = 0, 1, 2
HOME_WINDOW = 10000
# Home window properties (gone when Kodi closes): the POV and skin versions the home screen
# loaded with, and the ones the pack's patches were last applied to.
LOADED_WITH = "jgrice.pack.loaded_with"
PATCHED = "jgrice.pack.patched"


# When the service last ran an update check that reached the internet.
UPDATE_STAMP = "special://profile/addon_data/%s/updates_last" % ADDON.getAddonInfo("id")


def no_updates_at_startup():
    """Switch Kodi from installing updates by itself to notifying. Also puts the setting back if Kodi
    closed during install_updates(). "Never check" (picked by hand) is left alone."""
    if get_kodi_setting(UPDATE_MODE) == INSTALL_UPDATES:
        jsonrpc("Settings.SetSettingValue", setting=UPDATE_MODE, value=NOTIFY_ONLY)


def online(timeout=4):
    """True if the internet is reachable (TMDb, which every home row needs)."""
    try:
        socket.create_connection(("api.themoviedb.org", 443), timeout).close()
        return True
    except OSError:
        return False


def refresh_rows():
    """Have the home rows load again, without reloading the skin (POV's own widget refresh does this).
    Only on the home screen, with nothing playing and no dialog up. Returns True if it did."""
    if (not xbmc.getCondVisibility("Window.IsActive(home)") or xbmc.getCondVisibility(BUSY)
            or xbmc.getCondVisibility("Player.HasMedia")):
        return False
    xbmc.executebuiltin("UpdateLibrary(video,special://skin/foo)")
    return True


def addon_versions():
    """{add-on id: version} for every enabled add-on. One being replaced is briefly missing."""
    found = jsonrpc("Addons.GetAddons", properties=["version"]).get("result", {}).get("addons") or []
    return {a["addonid"]: a["version"] for a in found}


def install_updates(monitor, min_wait, quiet, limit, progress=None):
    """Have Kodi check its repositories and install every update. Returns when no add-on has changed
    for `quiet` seconds (after at least `min_wait`), or after `limit` seconds.
    Returns {add-on id: new version} for the add-ons that changed."""
    never = get_kodi_setting(UPDATE_MODE) not in (INSTALL_UPDATES, NOTIFY_ONLY)
    before = last = addon_versions()
    waited = still = 0
    jsonrpc("Settings.SetSettingValue", setting=UPDATE_MODE, value=INSTALL_UPDATES)
    try:
        xbmc.executebuiltin("UpdateAddonRepos")
        while waited < limit and (waited < min_wait or still < quiet):
            if monitor.waitForAbort(1) or (progress is not None and progress.iscanceled()):
                break
            waited += 1
            now = addon_versions()
            busy = now != last or xbmc.getCondVisibility(KODI_BUSY)
            still = 0 if busy else still + 1
            last = now
            if progress is not None:
                progress.update(min(95, int(100 * waited / (min_wait + quiet))))
    finally:
        # Installs already started carry on after this.
        jsonrpc("Settings.SetSettingValue", setting=UPDATE_MODE, value=NEVER_CHECK if never else NOTIFY_ONLY)
    changed = {a: v for a, v in last.items() if before.get(a) != v}
    log("add-on updates installed: %s" % (", ".join("%s %s" % c for c in sorted(changed.items())) or "none"))
    return changed


def updates_wanted():
    """False if Kodi is set to never check for updates (picked by hand)."""
    return get_kodi_setting(UPDATE_MODE) != NEVER_CHECK


def pov_and_skin():
    """The installed POV and skin versions as text, or "" while one is being replaced or missing."""
    # The service asks every few seconds, so use the info label (JSON-RPC would list every add-on).
    pair = [xbmc.getInfoLabel("System.AddonVersion(%s)" % a) for a in ("plugin.video.pov", SKIN)]
    return " / ".join(pair) if all(pair) else ""


def note_loaded_versions():
    """At service start: remember what the home screen loaded with. Kept if already noted, so an
    update that also restarted this service (a pack update) still gets its reload."""
    window = xbmcgui.Window(HOME_WINDOW)
    if not window.getProperty(LOADED_WITH):
        window.setProperty(LOADED_WITH, pov_and_skin())


def reload_after_update():
    """Called every few seconds by the service. If POV or the skin was updated (by the pack, Kodi or
    by hand) since the home screen loaded, put the pack's patches back and reload the home screen
    once, so its rows load from the new POV. Waits for the home screen to be open with nothing
    playing and no dialog up. Returns True when it reloaded."""
    current = pov_and_skin()
    window = xbmcgui.Window(HOME_WINDOW)
    loaded = window.getProperty(LOADED_WITH)
    if not current or loaded == current:
        return False
    if not loaded:
        window.setProperty(LOADED_WITH, current)
        return False
    if window.getProperty(PATCHED) != current:
        ensure_pov_fast_mode()
        ensure_pov_hides_unreleased()
        ensure_skin_patches()
        window.setProperty(PATCHED, current)
    if xbmc.getSkinDir() == SKIN:
        if (not xbmc.getCondVisibility("Window.IsActive(home)") or xbmc.getCondVisibility(BUSY)
                or xbmc.getCondVisibility("Player.HasMedia")):
            return False  # try again next time
        log("POV or the skin was updated (%s -> %s): reloading the home screen" % (loaded, current))
        xbmc.executebuiltin("ReloadSkin()")
    window.setProperty(LOADED_WITH, current)
    return True


def check_for_updates():
    """Install every available add-on update now, with a progress window, then say what happened."""
    dialog = xbmcgui.Dialog()
    progress = xbmcgui.DialogProgress()
    progress.create(NAME, "Checking for updates...\nThis also updates POV, the skin and the other add-ons.")
    changed = install_updates(xbmc.Monitor(), min_wait=20, quiet=10, limit=180, progress=progress)
    canceled = progress.iscanceled()
    latest = None if canceled else latest_pack_version()
    progress.close()
    if canceled:
        return
    pack = installed_pack_version()
    stuck = False
    lines = []
    if ADDON.getAddonInfo("id") in changed:
        lines.append("Updated to v%s." % pack)
    if "plugin.video.pov" in changed:
        lines.append("Updated POV to %s. The home screen reloads when you close Settings."
                     % changed["plugin.video.pov"])
    others = len(set(changed) - {ADDON.getAddonInfo("id"), "plugin.video.pov"})
    if others:
        lines.append("Updated %d other add-on%s." % (others, "" if others == 1 else "s"))
    if latest is None:
        lines.append("Couldn't reach the pack's repository. Check the internet connection and try again.")
    elif _vtuple(pack) < _vtuple(latest):
        stuck = True
        lines.append("v%s is out but Kodi didn't install it. If it only just came out, try again in 10 minutes. "
                     "If this pack was installed from a zip file, Kodi never updates it: install it once from "
                     "Justin's Kodi Repo." % latest)
    elif not lines:
        lines.append("Check finished. You're up to date (v%s)." % pack)
    if not stuck:
        dialog.ok(NAME, "\n".join(lines))
    elif dialog.yesno(NAME, "\n".join(lines), nolabel="Later", yeslabel="Open repo"):
        xbmc.executebuiltin("ActivateWindow(AddonBrowser,addons://repository.jgrice/,return)")


STUCK_MARKER = "special://profile/addon_data/%s/stuck_notice" % ADDON.getAddonInfo("id")


def warn_if_stuck(latest):
    """After an update run: if Kodi didn't install the newest pack two runs in a row, say so, once per
    version. (One miss is normal: GitHub can serve Kodi a list a few minutes old.) Without this a
    device that can't update itself would fall behind without anyone knowing."""
    if _vtuple(installed_pack_version()) >= _vtuple(latest):
        return
    seen = read_text(STUCK_MARKER)
    if seen != latest:
        if seen != latest + " told":
            write_text(STUCK_MARKER, latest)
        return
    log("v%s is out but Kodi didn't install it (was this pack installed from a zip file?)" % latest)
    xbmcgui.Dialog().notification(NAME, "Update didn't install. Open Settings > Check for updates",
                                  xbmcgui.NOTIFICATION_WARNING, 10000)
    write_text(STUCK_MARKER, latest + " told")


def clear_caches():
    """POV's 'clear all cache' (lists, metadata, scraper results): fixes stuck or stale rows.
    Then offers to clear Kodi's downloaded artwork too (frees storage; it downloads again as needed)."""
    xbmc.executebuiltin("RunPlugin(plugin://plugin.video.pov/?mode=clear_all_cache)")
    wait_for_quiet(3)
    if xbmcgui.Dialog().yesno(NAME, "Also clear Kodi's downloaded artwork?\n"
                              "Frees storage. Posters download again as you browse.",
                              nolabel="No", yeslabel="Clear"):
        progress = xbmcgui.DialogProgress()
        progress.create(NAME, "Clearing artwork...")
        removed = prune_textures(days=0, progress=progress)
        progress.close()
        xbmcgui.Dialog().notification(NAME, "Cleared %d images" % removed, xbmcgui.NOTIFICATION_INFO, 4000)


# ---------- artwork (texture cache) ----------

def prune_textures(days=30, progress=None, keep_going=None):
    """Remove downloaded artwork that hasn't been shown for `days` days (0 = all of it).
    Kodi never cleans its texture cache by itself, so on a Fire Stick it slowly fills storage.
    Only images that came from the internet are removed; skin and add-on images stay.
    keep_going() is checked between images (the idle cleanup stops when the remote is used).
    Returns how many were removed."""
    rules = [{"field": "url", "operator": "startswith", "value": "http"}]
    if days:
        cutoff = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - days * 86400))
        rules.append({"field": "lastused", "operator": "lessthan", "value": cutoff})
    res = jsonrpc("Textures.GetTextures", properties=["lastused"], filter={"and": rules})
    textures = res.get("result", {}).get("textures") or []
    removed = 0
    for i, tex in enumerate(textures):
        if progress is not None:
            if progress.iscanceled():
                break
            progress.update(int(100 * i / len(textures)), "Clearing artwork... %d of %d" % (i, len(textures)))
        if keep_going is not None and not keep_going():
            break
        if "error" not in jsonrpc("Textures.RemoveTexture", textureid=tex["textureid"]):
            removed += 1
    log("artwork cleanup: removed %d of %d (older than %s days)" % (removed, len(textures), days or "any"))
    return removed


# ---------- this device: info, phone remote, sound ----------

def free_space_mb():
    try:
        st = os.statvfs(xbmcvfs.translatePath("special://home/"))
        return st.f_bavail * st.f_frsize // (1024 * 1024)
    except (AttributeError, OSError):  # Windows has no statvfs
        label = xbmc.getInfoLabel("System.FreeSpace")
        return label or "unknown"


def addon_version(addon_id):
    try:
        return xbmcaddon.Addon(addon_id).getAddonInfo("version")
    except RuntimeError:
        return "not installed"


def last_update_check():
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(read_text(UPDATE_STAMP))))
    except (TypeError, ValueError, OverflowError, OSError):
        return "not yet"


def device_info():
    cfg = load_config()
    free = free_space_mb()
    textures = jsonrpc("Textures.GetTextures", properties=["lastused"],
                       filter={"field": "url", "operator": "startswith", "value": "http"})
    status = signed_in()
    lines = [
        "[B]Device[/B]: %s, %s RAM" % (cfg["label"], xbmc.getInfoLabel("System.Memory(total)")),
        "[B]Video cache[/B]: %s MB" % get_kodi_setting("filecache.memorysize"),
        "[B]Free storage[/B]: %s" % (("%d MB" % free) if isinstance(free, int) else free),
        "[B]Cached artwork[/B]: %d images" % len(textures.get("result", {}).get("textures") or []),
        "[B]IP address[/B]: %s" % xbmc.getIPAddress(),
        "",
        "[B]Kodi[/B]: %s" % xbmc.getInfoLabel("System.BuildVersion"),
        "[B]%s[/B]: %s" % (NAME, VERSION),
        "[B]Last update check[/B]: %s" % last_update_check(),
        "[B]POV[/B]: %s" % addon_version("plugin.video.pov"),
        "[B]Arctic Horizon 2[/B]: %s" % addon_version(SKIN),
        "",
        "[B]TorBox[/B]: %s" % ("signed in" if status["TorBox"] else "not signed in"),
        "[B]Trakt[/B]: %s" % ("signed in" if status["Trakt"] else "not signed in"),
        "[B]Phone remote[/B]: %s" % ("on" if get_kodi_setting("services.webserver") else "off"),
        "[B]Sound[/B]: %s" % ("soundbar / receiver (Dolby passthrough)" if passthrough_on() else "TV (Kodi decodes)"),
    ]
    xbmcgui.Dialog().textviewer("%s: device info" % NAME, "\n".join(lines))


def secure_webserver():
    """Never leave Kodi's web server open without a password (anyone on the network could control
    Kodi and read add-on settings). If it is on without one, give it a generated password."""
    if not get_kodi_setting("services.webserver"):
        return
    if get_kodi_setting("services.webserverauthentication") and get_kodi_setting("services.webserverpassword"):
        return
    if not get_kodi_setting("services.webserverpassword"):
        jsonrpc("Settings.SetSettingValue", setting="services.webserverpassword", value=new_password())
    jsonrpc("Settings.SetSettingValue", setting="services.webserverauthentication", value=True)
    log("web server was on without a password; password protection turned on")


def new_password():
    """Easy to type on a phone: 3 groups of 4 lowercase letters/digits, no look-alikes."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(3))


def phone_remote_details():
    return ("Kore or Yatse on your phone > Add host:\n"
            "Address [B]%s[/B]   Port [B]%s[/B]\n"
            "User [B]%s[/B]   Password [B]%s[/B]" % (
                xbmc.getIPAddress(), get_kodi_setting("services.webserverport"),
                get_kodi_setting("services.webserverusername"), get_kodi_setting("services.webserverpassword")))


def phone_remote():
    """Control Kodi and type searches from a phone (Kore / Yatse), through Kodi's web server.
    Always password protected; the password is generated on this device and never leaves it."""
    dialog = xbmcgui.Dialog()
    if get_kodi_setting("services.webserver"):
        secure_webserver()
        if not dialog.yesno(NAME, "Phone remote is on.\n" + phone_remote_details(),
                            nolabel="Turn off", yeslabel="OK"):
            jsonrpc("Settings.SetSettingValue", setting="services.webserver", value=False)
            dialog.notification(NAME, "Phone remote turned off", xbmcgui.NOTIFICATION_INFO, 4000)
        return
    if not dialog.yesno(NAME, "Use your phone as a remote and keyboard?\n"
                        "Turns on Kodi's web server with a password made for this device. "
                        "Kodi asks you to confirm next: choose Yes.", nolabel="Cancel", yeslabel="Turn on"):
        return
    if not get_kodi_setting("services.webserverpassword"):
        jsonrpc("Settings.SetSettingValue", setting="services.webserverpassword", value=new_password())
    jsonrpc("Settings.SetSettingValue", setting="services.webserverauthentication", value=True)
    jsonrpc("Settings.SetSettingValue", setting="services.webserver", value=True)  # Kodi asks to confirm
    if get_kodi_setting("services.webserver"):
        dialog.ok(NAME, "Phone remote is on.\n" + phone_remote_details())
    else:
        dialog.ok(NAME, "Phone remote was not turned on.")


PASSTHROUGH = ("audiooutput.passthrough", "audiooutput.ac3passthrough", "audiooutput.eac3passthrough")


def passthrough_on():
    return bool(get_kodi_setting("audiooutput.passthrough"))


def sound_output():
    """TV speakers: Kodi decodes all audio (default). Soundbar/receiver over HDMI ARC: pass Dolby
    Digital and Dolby Digital Plus (incl. Atmos) straight through. DTS and TrueHD stay decoded,
    since most TVs can't pass them over ARC."""
    dialog = xbmcgui.Dialog()
    current = 1 if passthrough_on() else 0
    choice = dialog.select("Sound output (now: %s)" % ("soundbar / receiver" if current else "TV"), [
        "TV speakers (Kodi decodes all audio)",
        "Soundbar or receiver (Dolby Digital / DD+ / Atmos passthrough)",
    ], preselect=current)
    if choice < 0 or choice == current:
        return
    for key in PASSTHROUGH:
        jsonrpc("Settings.SetSettingValue", setting=key, value=bool(choice))
    if passthrough_on() == bool(choice):
        dialog.notification(NAME, "Sound output changed", xbmcgui.NOTIFICATION_INFO, 4000)
    else:
        dialog.ok(NAME, "Kodi didn't accept the change. Set it under Kodi settings > System > Audio.")


def show_menu(heading, items):
    """A pick list that comes back after each action, with that item still focused.
    Back closes it. Items marked leave=True open another screen, so the list closes after them."""
    choice = 0
    while True:
        choice = xbmcgui.Dialog().select(heading, [label for label, _, _ in items], preselect=choice)
        if choice < 0:
            return
        _, action, leave = items[choice]
        action()
        if leave:
            return


def this_device_menu():
    show_menu("This device", [
        ("Device info", device_info, False),
        ("Phone remote (Kore / Yatse)", phone_remote, False),
        ("Sound output: TV or soundbar", sound_output, False),
    ])


def set_up_and_sign_in(confirm=True):
    if set_up_device(confirm=confirm):
        offer_sign_in()
        finish_with_restart_notice()


# The Settings menu. The home bar's Settings item opens it; the same items, in the same order
# and words, are the Settings tab's Browse row (home/skin.arctic.horizon.2-settings.DATA.xml,
# each running RunScript(<pack id>,<action>)). Change both together.
# (label, RunScript action, function, leave): leave=True opens another screen or reloads the skin,
# so the menu closes after it.
SETTINGS = [
    ("Sign in to TorBox / Trakt", "signin", sign_in, False),
    ("This device", "device", this_device_menu, False),
    ("POV settings", "povsettings", open_pov_settings, False),
    ("POV menu", "povmenu", open_pov_menu, True),
    ("Kodi settings", "kodisettings", open_kodi_settings, True),
    ("Check for updates", "update", check_for_updates, False),
    ("Clear caches", "clearcache", clear_caches, False),
    ("Set up this device", "setup", set_up_and_sign_in, True),
    ("Reset home screen", "resethome", reset_home, True),
]


def menu():
    """The Settings menu (Settings on the home bar, or the pack in Program add-ons)."""
    show_menu("Settings", [(label, func, leave) for label, _, func, leave in SETTINGS])


def wait_for_quiet(seconds=3):
    """Let a skin reload / 'keep skin?' prompt finish before showing another dialog."""
    monitor = xbmc.Monitor()
    quiet = 0
    while quiet < seconds * 2 and not monitor.abortRequested():
        quiet = 0 if xbmc.getCondVisibility("System.HasActiveModalDialog") else quiet + 1
        monitor.waitForAbort(0.5)


def offer_sign_in():
    wait_until(lambda: True, seconds_quiet=3, timeout=120)
    if all(signed_in().values()):
        return
    if xbmcgui.Dialog().yesno(NAME, "Last step: sign in to TorBox and Trakt?\n"
                              "You'll scan a QR code with your phone for each, one after the other.",
                              nolabel="Later", yeslabel="Sign in"):
        sign_in()
    else:
        xbmcgui.Dialog().notification(NAME, "You can sign in later from Settings > Sign in to TorBox / Trakt",
                                      xbmcgui.NOTIFICATION_INFO, 5000)


def menu_first_run():
    """Shown once Kodi has finished installing everything. 'Not now' asks again next time Kodi starts."""
    label = load_config()["label"]
    if not xbmcgui.Dialog().yesno(NAME, f"Welcome! Set up this {label} now?\n"
                                  "Applies the settings, the POV home screen on Arctic Horizon 2, "
                                  "then TorBox / Trakt sign-in. Takes about a minute.",
                                  nolabel="Not now", yeslabel="Set up"):
        return
    set_up_and_sign_in(confirm=False)


def apply_updated_settings():
    """After a pack update: apply the new version's settings, and its home screen when the update
    changed the home rows. Nothing to answer, unless that would replace home menu edits made by hand."""
    if applied_version() == VERSION:
        return
    cfg = load_config()
    if get_kodi_setting(UPDATE_MODE) == NEVER_CHECK:  # picked by hand; the pack never turns it back on
        cfg["settings"].pop(UPDATE_MODE, None)
    failed = apply_settings(cfg)
    needs_restart = write_advancedsettings(cfg)
    if failed:
        log("settings that could not be set: %s" % ", ".join(failed))
    new_home = home_layout_changed() and xbmc.getSkinDir() == SKIN
    if new_home and home_edited():
        new_home = xbmcgui.Dialog().yesno(
            NAME, f"{NAME} {VERSION} has new home screen rows.\nUse them? This replaces the changes "
                  "made to this device's home menu.", nolabel="Keep mine", yeslabel="Use new")
    if new_home:
        install_home_layout()
        reload_home()
    mark_setup_done()
    xbmcgui.Dialog().notification(
        NAME, "Updated to %s.%s" % (VERSION, " Restart Kodi once to finish." if needs_restart else ""),
        xbmcgui.NOTIFICATION_INFO, 8000)


# ---------- startup repair ----------
REPAIR_MARKER = "special://profile/addon_data/%s/repair_declined" % ADDON.getAddonInfo("id")


def home_problem():
    """Why the pack's home screen can't be showing on a device that was set up, or "" if all is well."""
    missing = missing_addons()
    if missing:
        return "missing: " + ", ".join(missing)
    off = [a for a in REQUIRED_ADDONS if not xbmc.getCondVisibility("System.AddonIsEnabled(%s)" % a)]
    if off:
        return "turned off: " + ", ".join(off)
    if xbmc.getSkinDir() != SKIN:
        return "Kodi is using another skin"
    return ""


def offer_repair(monitor):
    """At startup: if POV or the skin is gone or off, or Kodi fell back to another skin, offer to put
    it back. "Not now" is remembered until something else is wrong, so a skin picked on purpose stays."""
    if home_problem():
        monitor.waitForAbort(10)  # an add-on being updated is missing for a moment
    problem = home_problem()
    if not problem:
        if xbmcvfs.exists(REPAIR_MARKER):
            xbmcvfs.delete(REPAIR_MARKER)
        return
    if monitor.abortRequested() or read_text(REPAIR_MARKER) == problem:
        return
    log("home screen problem: %s" % problem)
    if xbmcgui.Dialog().yesno(NAME, "The pack's home screen isn't working (%s).\nPut it back?" % problem,
                              nolabel="Not now", yeslabel="Repair"):
        repair_home()
    else:
        write_text(REPAIR_MARKER, problem)


def repair_home():
    """Turn on, install and switch to whatever the home screen needs. Returns True if it is back."""
    enable_required_addons()
    for addon_id in missing_addons():
        run_and_wait("InstallAddon(%s)" % addon_id)  # Kodi asks to confirm
    if missing_addons():
        wait_for_addons(timeout=300)
    if not missing_addons():
        if home_layout_changed() and not home_edited():
            install_home_layout()
        if switch_to_skin() and wait_for_skin():
            apply_skin_settings()
    problem = home_problem()
    if problem:
        xbmcgui.Dialog().ok(NAME, "The home screen still isn't right (%s).\nCheck the internet connection, then open "
                                  "Add-ons > Program add-ons > %s > Set up this device." % (problem, NAME))
    return not problem
