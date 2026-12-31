"""Justin's Pack: the Settings menu, shown when the pack is opened from Program add-ons or the home bar.
RunScript(<pack id>,<action>) runs one action directly: the Settings tab's Browse row uses the
actions in packlib.SETTINGS, and the home bar's Search item uses "search"."""
import sys

import failsafe

try:
    import packlib
except Exception:
    import xbmcgui
    failsafe.let_kodi_update()
    xbmcgui.Dialog().ok("Justin's Pack", "This version of the pack can't start. Kodi is checking for a fixed "
                                         "version now.\nTry again in a few minutes.")
    raise SystemExit

ACTIONS = {action: func for _, action, func, _ in packlib.SETTINGS}
ACTIONS["search"] = packlib.search

action = sys.argv[1] if len(sys.argv) > 1 else ""
ACTIONS.get(action, packlib.menu)()
