"""Last resort when the pack's own code can't run (a bad release, a damaged file).

The pack tells Kodi not to install updates by itself and installs them from its service. If the
service can't start, nothing would install updates, including the one that fixes it. So hand
updates back to Kodi. Keep this file free of imports from the rest of the pack.
"""
import json
import traceback

import xbmc

AUTO, NEVER = 0, 2


def _rpc(method, **params):
    return json.loads(xbmc.executeJSONRPC(json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})))


def let_kodi_update():
    """Log the error being handled, let Kodi install updates, and have it check now."""
    xbmc.log("[Justin's Pack] can't run; letting Kodi install updates itself:\n%s" % traceback.format_exc(),
             xbmc.LOGERROR)
    mode = _rpc("Settings.GetSettingValue", setting="general.addonupdates").get("result", {}).get("value")
    if mode == NEVER:  # picked by hand
        return
    _rpc("Settings.SetSettingValue", setting="general.addonupdates", value=AUTO)
    xbmc.executebuiltin("UpdateAddonRepos")
