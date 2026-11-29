"""Justin's Pack shared code: device setup, home layout, sign-in.

settings.json in each pack folder describes the device profile:
  label             shown in prompts ("Fire Stick", "PC")
  cache_by_ram      pick filecache.memorysize from the device's RAM (Fire Stick)
  settings          Kodi settings (Kodi 21 ids), applied via JSON-RPC
  pov               POV add-on settings (non-secret only)
  disable_addons    add-ons to turn off (e.g. version check, useless on Android)
  advancedsettings  written to userdata/advancedsettings.xml if none exists yet
  alternatives      fallback values for settings whose valid values vary by Kodi build

The home screen layout (Arctic Horizon 2 menus and widget rows pointing at POV)
comes from the home/ folder and is copied into Skin Shortcuts' data folder.
"""
import json
import os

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


def apply_settings(cfg):
    """Apply Kodi, POV and add-on settings. Returns a list of things that failed."""
    failed = []
    alternatives = cfg.get("alternatives", {})
    for key, value in device_settings(cfg).items():
        if not set_kodi_setting(key, value, alternatives):
            failed.append(key)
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
    write_keymap(cfg)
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
    xbmcvfs.mkdirs("special://profile/keymaps/")
    f = xbmcvfs.File(KEYMAP_PATH, "w")
    f.write(content)
    f.close()
    xbmc.executebuiltin("Action(reloadkeymaps)")


POV_ADDON_XML = "special://home/addons/plugin.video.pov/addon.xml"


def ensure_pov_fast_mode():
    """POV's 'reuse language invoker' keeps it loaded between screens (much faster menus).
    POV ships with it on; this turns it back on if it was switched off. Takes effect after a restart.
    Returns True if it had to be changed."""
    if not xbmcvfs.exists(POV_ADDON_XML):
        return False
    f = xbmcvfs.File(POV_ADDON_XML)
    text = f.read()
    f.close()
    if "<reuselanguageinvoker>false</reuselanguageinvoker>" not in text:
        return False
    f = xbmcvfs.File(POV_ADDON_XML, "w")
    f.write(text.replace("<reuselanguageinvoker>false</reuselanguageinvoker>",
                         "<reuselanguageinvoker>true</reuselanguageinvoker>"))
    f.close()
    try:
        xbmcaddon.Addon("plugin.video.pov").setSetting("reuse_language_invoker", "true")
    except RuntimeError:
        pass
    return True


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
        f = xbmcvfs.File(path)
        current = f.read()
        f.close()
        pack_written = ADVANCED_MARK in current or "<imageres>540</imageres>" in current  # 1.x files had no marker
        if current.replace(ADVANCED_MARK + "\n", "") == cfg["advancedsettings"] or not pack_written:
            return False
    f = xbmcvfs.File(path, "w")
    f.write(content)
    f.close()
    return True


def install_home_layout():
    """Copy the POV home layout into Skin Shortcuts and force it to rebuild menus."""
    src = os.path.join(PATH, "home")
    xbmcvfs.mkdirs(SHORTCUTS_DATA)
    pack_id = ADDON.getAddonInfo("id")
    # Drop menu/row files from earlier pack versions so removed rows don't linger.
    _, existing = xbmcvfs.listdir(SHORTCUTS_DATA)
    for name in existing:
        if name.startswith(SKIN + "-") and name.endswith(".DATA.xml"):
            xbmcvfs.delete(SHORTCUTS_DATA + name)
    for name in os.listdir(src):
        with open(os.path.join(src, name), encoding="utf-8") as f:
            text = f.read().replace("{PACK_ID}", pack_id)  # the home item that opens this pack's menu
        out = xbmcvfs.File(SHORTCUTS_DATA + name, "w")
        out.write(text)
        out.close()
    # Deleting the hash makes Skin Shortcuts rebuild the menus on next home screen load.
    xbmcvfs.delete(SHORTCUTS_DATA + SKIN + ".hash")


# Arctic Horizon 2 skin options set on every device. Home.DisableSearchMenu hides the
# skin's own search icon, since the home menu has POV's Search.
SKIN_BOOLS = ("Home.DisableSearchMenu",)
# View for POV's folder menus (content "none"): 500 = Square Wall, smaller tiles, more per screen.
# Stored per plugin by script.skinvariables, so other add-ons keep the skin default.
POV_FOLDER_VIEW = "500"
VIEWTYPES_FILE = "special://profile/addon_data/script.skinvariables/%s-viewtypes.json" % SKIN


def read_viewtypes():
    """Skin Variables' saved views for Arctic Horizon 2, or None until the skin has made the file."""
    if not xbmcvfs.exists(VIEWTYPES_FILE):
        return None
    try:
        f = xbmcvfs.File(VIEWTYPES_FILE)
        data = json.loads(f.read() or "{}")
        f.close()
        return data
    except Exception:
        return None


def set_pov_folder_view():
    """Give POV's folder menus their own view. Returns True when it is in place.
    Writes Skin Variables' file directly (its own 'pick a view' call errors when given
    a view id), then has it rebuild the skin's view rules, which reloads the skin once."""
    data = read_viewtypes()
    if data is None:
        return False
    if data.get("plugin.video.pov", {}).get("none") == POV_FOLDER_VIEW:
        return True
    data.setdefault("plugin.video.pov", {})["none"] = POV_FOLDER_VIEW
    f = xbmcvfs.File(VIEWTYPES_FILE, "w")
    f.write(json.dumps(data))
    f.close()
    xbmc.executebuiltin("RunScript(script.skinvariables,action=buildviews,force=True)")
    return True


SKIN_MARKER = "special://profile/addon_data/%s/skin_applied" % ADDON.getAddonInfo("id")


def apply_skin_profile(cfg):
    """The pack's "skin" section (Fire Stick: lighter backgrounds). Applied once per pack
    version, so changes made by hand in the skin settings stick until the next update."""
    done = ""
    if xbmcvfs.exists(SKIN_MARKER):
        f = xbmcvfs.File(SKIN_MARKER)
        done = f.read().strip()
        f.close()
    if done == VERSION:
        return
    skin = cfg.get("skin", {})
    for name, value in skin.get("strings", {}).items():
        xbmc.executebuiltin("Skin.SetString(%s,%s)" % (name, value))
    for name, on in skin.get("bools", {}).items():
        xbmc.executebuiltin("Skin.SetBool(%s)" % name if on else "Skin.Reset(%s)" % name)
    xbmcvfs.mkdirs("special://profile/addon_data/%s/" % ADDON.getAddonInfo("id"))
    f = xbmcvfs.File(SKIN_MARKER, "w")
    f.write(VERSION)
    f.close()


def apply_skin_settings():
    """Skin settings only take while Arctic Horizon 2 is the active skin; returns True once set."""
    if xbmc.getSkinDir() != SKIN:
        return False
    for name in SKIN_BOOLS:
        if not xbmc.getCondVisibility("Skin.HasSetting(%s)" % name):
            xbmc.executebuiltin("Skin.SetBool(%s)" % name)
    apply_skin_profile(load_config())
    return set_pov_folder_view()


REQUIRED_ADDONS = ("plugin.video.pov", "script.module.magneto", SKIN, "script.skinshortcuts", "script.skinvariables")
BUSY = ("System.HasActiveModalDialog | Window.IsActive(busydialog) | Window.IsActive(busydialognocancel) "
        "| Window.IsVisible(extendedprogressdialog) | Window.IsVisible(Custom_1198_Startup.xml)")


def missing_addons():
    return [a for a in REQUIRED_ADDONS if not xbmc.getCondVisibility("System.HasAddon(%s)" % a)]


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
    progress = xbmcgui.DialogProgressBG()
    progress.create(NAME, "Setting up: checking add-ons...")
    if missing_addons() and not wait_for_addons(timeout=300):
        progress.close()
        dialog.ok(NAME, "Some add-ons are still missing: %s.\n"
                        "Let Kodi finish installing (or install Justin's Pack again), then run "
                        "Settings > Set Up This Device." % ", ".join(missing_addons()))
        return False
    progress.update(25, NAME, "Setting up: applying settings...")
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
                        "Pick it under Kodi Settings > Interface > Skin, then run Settings > Reset Home Screen.")
        return True
    apply_skin_settings()  # may rebuild the skin's views and reload once
    xbmc.Monitor().waitForAbort(2)
    wait_for_skin()
    if failed:
        dialog.ok(NAME, "Setup finished, but these settings could not be set:\n" + ", ".join(failed))
    if needs_restart:
        write_marker(RESTART_MARKER, "1")
    return True


RESTART_MARKER = "special://profile/addon_data/%s/restart_needed" % ADDON.getAddonInfo("id")


def write_marker(path, text):
    xbmcvfs.mkdirs("special://profile/addon_data/%s/" % ADDON.getAddonInfo("id"))
    f = xbmcvfs.File(path, "w")
    f.write(text)
    f.close()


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
    xbmcgui.Dialog().notification(NAME, "Home screen reset. Reloading the skin...", xbmcgui.NOTIFICATION_INFO, 4000)
    if switch_to_skin() and wait_for_skin():
        apply_skin_settings()


def open_pov_settings():
    """POV's own Settings menu (its settings, My Services, cache cleaning, view modes...)."""
    xbmc.executebuiltin('ActivateWindow(Videos,"plugin://plugin.video.pov/?mode=navigator.settings",return)')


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
    xbmcvfs.mkdirs("special://profile/addon_data/%s/" % ADDON.getAddonInfo("id"))
    f = xbmcvfs.File(FIRST_RUN_MARKER, "w")
    f.write(VERSION)
    f.close()


def applied_version():
    if not xbmcvfs.exists(FIRST_RUN_MARKER):
        return None
    f = xbmcvfs.File(FIRST_RUN_MARKER)
    v = f.read().strip()
    f.close()
    return v


def setup_done():
    return xbmcvfs.exists(FIRST_RUN_MARKER)


REPO_ADDONS_XML = "https://raw.githubusercontent.com/jgrice/kodi-repo/main/docs/addons.xml"


def _vtuple(v):
    return tuple(int(x) if x.isdigit() else 0 for x in str(v).split("."))


def latest_pack_version():
    """The pack version the repo is serving right now, or None if it can't be reached."""
    import re
    import time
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


def wait_for_repo_check(progress, monitor, start, end, limit=60):
    """Run Kodi's own repository check and wait until its background progress has finished."""
    xbmc.executebuiltin("UpdateAddonRepos")
    waited, quiet, seen = 0.0, 0, False
    while waited < limit and not monitor.abortRequested() and not progress.iscanceled():
        busy = xbmc.getCondVisibility(KODI_BUSY)
        seen = seen or busy
        quiet = 0 if busy else quiet + 1
        if (seen and quiet >= 6) or (not seen and waited >= 8):  # finished, or nothing to show
            return
        monitor.waitForAbort(0.5)
        waited += 0.5
        progress.update(start + int((end - start) * waited / limit))


def check_for_updates():
    """Check every repository (Kodi's own check, with a progress window), wait for a newer pack
    to install, then say what happened."""
    dialog = xbmcgui.Dialog()
    monitor = xbmc.Monitor()
    progress = xbmcgui.DialogProgress()
    progress.create(NAME, "Checking for updates...\nThis also checks POV, the skin and the other add-ons.")
    current = installed_pack_version()
    wait_for_repo_check(progress, monitor, 0, 40)
    latest = latest_pack_version()
    if progress.iscanceled():
        progress.close()
        return
    if latest is None:
        progress.close()
        dialog.ok(NAME, "Couldn't reach the repository. Check the internet connection and try again.")
        return
    if _vtuple(installed_pack_version()) >= _vtuple(latest):
        progress.close()
        now = installed_pack_version()
        if now != current:
            dialog.ok(NAME, "Updated to v%s.\nIf it asks to apply new settings, choose Apply." % now)
        else:
            dialog.ok(NAME, "Check finished. You're up to date (v%s)." % now)
        return
    waited, limit = 0, 120
    while waited < limit and not monitor.abortRequested() and not progress.iscanceled():
        progress.update(40 + int(60 * waited / limit), "Update found: v%s (you have v%s).\nDownloading and installing... %ds"
                        % (latest, current, waited))
        if _vtuple(installed_pack_version()) >= _vtuple(latest):
            progress.close()
            dialog.ok(NAME, "Updated to v%s.\nIf it asks to apply new settings, choose Apply." % latest)
            return
        monitor.waitForAbort(2)
        waited += 2
    canceled = progress.iscanceled()
    progress.close()
    if not canceled:
        dialog.ok(NAME, "v%s is available but Kodi hasn't installed it yet.\n"
                        "It usually finishes in the background. If not, install it from zip: "
                        "Add-ons > Install from zip file > jgrice." % latest)


def clear_caches():
    """POV's 'clear all cache' (lists, metadata, scraper results): fixes stuck or stale rows."""
    xbmc.executebuiltin("RunPlugin(plugin://plugin.video.pov/?mode=clear_all_cache)")


def set_up_and_sign_in(confirm=True):
    if set_up_device(confirm=confirm):
        offer_sign_in()
        finish_with_restart_notice()


def menu():
    """The pack menu (Settings on the home bar, or the pack in Program add-ons)."""
    items = [
        ("POV settings", open_pov_settings),
        ("Sign in to TorBox / Trakt", sign_in),
        ("Kodi settings", lambda: xbmc.executebuiltin("ActivateWindow(Settings)")),
        ("Clear caches (fixes stuck or stale rows)", clear_caches),
        ("Check for updates now", check_for_updates),
        ("Set up this device", set_up_and_sign_in),
        ("Reset home screen", reset_home),
    ]
    choice = xbmcgui.Dialog().select("%s  v%s" % (NAME, VERSION), [label for label, _ in items])
    if choice >= 0:
        items[choice][1]()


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
        xbmcgui.Dialog().notification(NAME, "You can sign in later from Settings > Sign In",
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


def offer_updated_settings():
    """After a pack update: offer to apply the new version's settings (not the home layout)."""
    if applied_version() == VERSION:
        return
    if xbmcgui.Dialog().yesno(NAME, f"{NAME} was updated to {VERSION}.\n"
                              "Apply its latest recommended settings? Your home screen is left as is.",
                              nolabel="Not now", yeslabel="Apply"):
        failed = apply_settings(load_config())
        needs_restart = write_advancedsettings(load_config())
        if failed:
            xbmcgui.Dialog().ok(NAME, "These settings could not be set:\n" + ", ".join(failed))
        if needs_restart:
            xbmcgui.Dialog().ok(NAME, "Restart Kodi once to finish applying the update.")
    mark_setup_done()  # ask once per version either way
