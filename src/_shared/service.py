"""Justin's Pack service.

Kodi starts this right after the pack is installed or updated, and at every login.
- Device not set up yet: once Kodi is idle, offer setup.
- Set up: re-apply the POV unreleased-movies filter and the profile's skin patches (updates remove them).
- Pack updated since setup: apply the new version's settings, and its home rows if they changed.
- POV or the skin is gone or off, or Kodi fell back to another skin: offer to put it back.
- Arctic Horizon 2 active: apply the pack's skin options (hide the skin's own search icon).
- Then keeps running (prewarm.py): reloads the home screen after a POV update, and while Kodi is
  idle installs add-on updates and pre-loads home screen widget artwork.

Every step runs through packlib.guarded(), so one failing never stops the service from reaching
its update loop. If the pack's code can't load at all, failsafe.py hands updates back to Kodi.
"""
import xbmc

import failsafe


def wait_until_idle(monitor):
    """Wait for install/skin-switch dialogs to close, then a short settle."""
    quiet = 0
    while not monitor.abortRequested() and quiet < 6:
        busy = xbmc.getCondVisibility("System.HasActiveModalDialog | Window.IsActive(busydialog) "
                                      "| Window.IsActive(busydialognocancel) | Window.IsActive(extendedprogressdialog)")
        quiet = 0 if busy else quiet + 1
        if monitor.waitForAbort(0.5):
            return False
    return True


def first_run(packlib, monitor):
    # Right after install Kodi is still downloading POV, the skin and their helpers, and may be
    # asking about switching skin. Wait for all of that before the Welcome prompt.
    if packlib.wait_for_addons() and wait_until_idle(monitor):
        packlib.menu_first_run()


def start_up(packlib, monitor):
    guarded = packlib.guarded
    guarded(packlib.note_loaded_versions)
    guarded(packlib.secure_webserver)
    # POV updates replace its files: put the unreleased-movies filter back (takes effect next start).
    guarded(packlib.ensure_pov_hides_unreleased)
    # Skin updates replace its files too: put the skin patches back (reloaded below to use them).
    skin_patched = guarded(packlib.ensure_skin_patches)
    guarded(packlib.note_home_files)
    if packlib.applied_version() != packlib.VERSION and wait_until_idle(monitor):
        guarded(packlib.apply_updated_settings)
    if wait_until_idle(monitor):
        guarded(packlib.offer_repair, monitor)
    if skin_patched and xbmc.getSkinDir() == packlib.SKIN and wait_until_idle(monitor):
        xbmc.executebuiltin("ReloadSkin()")


def main():
    import packlib
    import prewarm

    monitor = xbmc.Monitor()
    setup_done = packlib.setup_done()
    if setup_done:
        # First thing: Kodi's own startup check is already running and must not replace POV now.
        packlib.guarded(packlib.no_updates_at_startup)
    started_online = packlib.guarded(packlib.online)
    packlib.guarded(start_up if setup_done else first_run, packlib, monitor)

    # Skin options can only be set while Arctic Horizon 2 is active, which after first-run
    # setup is a few seconds later (once the user keeps the skin). Keep trying for 10 minutes.
    for _ in range(300):
        if packlib.guarded(packlib.apply_skin_settings) or monitor.waitForAbort(2):
            break

    prewarm.loop(monitor, started_online)


try:
    main()
except Exception:
    failsafe.let_kodi_update()
