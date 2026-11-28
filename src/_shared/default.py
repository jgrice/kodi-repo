"""Justin's Pack: menu shown when the pack is opened from Program add-ons or the home bar.
RunScript(<pack id>,<action>) runs one action directly (used by the home bar's Justin's Pack row)."""
import sys

import packlib

ACTIONS = {
    "setup": lambda: packlib.set_up_device() and packlib.offer_sign_in(),
    "signin": packlib.sign_in,
    "clearcache": packlib.clear_caches,
    "update": packlib.check_for_updates,
    "resethome": packlib.reset_home,
}

action = sys.argv[1] if len(sys.argv) > 1 else ""
ACTIONS.get(action, packlib.menu)()
