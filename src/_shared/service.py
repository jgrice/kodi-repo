"""Justin's Pack service.

Kodi starts this right after the pack is installed or updated, and at every login.
- Device not set up yet: once Kodi is idle, offer setup.
- Set up: re-apply the POV unreleased-movies filter and the profile's skin patches (updates remove them).
- Pack updated since setup: offer to apply the new version's settings, and its home rows if they changed.
- Arctic Horizon 2 active: apply the pack's skin options (hide the skin's own search icon).
- Then keeps running (prewarm.py): reloads the home screen after a POV update, and while Kodi is
  idle installs add-on updates and pre-loads home screen widget artwork.
"""
import xbmc

import packlib
import prewarm

monitor = xbmc.Monitor()


def wait_until_idle():
    """Wait for install/skin-switch dialogs to close, then a short settle."""
    quiet = 0
    while not monitor.abortRequested() and quiet < 6:
        busy = xbmc.getCondVisibility("System.HasActiveModalDialog | Window.IsActive(busydialog) "
                                      "| Window.IsActive(busydialognocancel) | Window.IsActive(extendedprogressdialog)")
        quiet = 0 if busy else quiet + 1
        if monitor.waitForAbort(0.5):
            return False
    return True


if not packlib.setup_done():
    # Right after install Kodi is still downloading POV, the skin and their helpers, and may be
    # asking about switching skin. Wait for all of that before the Welcome prompt.
    if packlib.wait_for_addons() and wait_until_idle():
        packlib.menu_first_run()
else:
    # First thing: Kodi's own startup check is already running and must not replace POV now.
    packlib.no_updates_at_startup()
    packlib.note_loaded_versions()
    # POV updates replace its files: put the unreleased-movies filter back (takes effect next start).
    packlib.ensure_pov_hides_unreleased()
    # Skin updates replace its files too: put the skin patches back (reloaded below to use them).
    skin_patched = packlib.ensure_skin_patches()
    if packlib.applied_version() != packlib.VERSION and wait_until_idle():
        packlib.offer_updated_settings()
    if skin_patched and xbmc.getSkinDir() == packlib.SKIN and wait_until_idle():
        xbmc.executebuiltin("ReloadSkin()")

# Skin options can only be set while Arctic Horizon 2 is active, which after first-run
# setup is a few seconds later (once the user keeps the skin). Keep trying for 10 minutes.
for _ in range(300):
    if packlib.apply_skin_settings() or monitor.waitForAbort(2):
        break

prewarm.loop(monitor)
