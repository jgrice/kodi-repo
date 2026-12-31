"""A tiny fake Kodi: just enough of xbmc, xbmcaddon, xbmcgui and xbmcvfs to run the pack's code on
a computer, with special:// paths in a temporary folder. install() puts it in sys.modules.
It can't show how a real device behaves; it catches crashes and wrong decisions."""
import importlib
import json
import os
import shutil
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"


class Kodi:
    """State the tests set and read."""

    def __init__(self, pack):
        self.pack = pack
        self.root = Path(tempfile.mkdtemp())
        self.path = self.root / "home/addons" / pack
        shutil.copytree(SRC / "_shared", self.path, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(SRC / pack, self.path, dirs_exist_ok=True)
        (self.root / "profile").mkdir()
        self.settings = {"general.addonupdates": 1}
        self.versions = {pack: "9.9.9", "plugin.video.pov": "1.0", "skin.arctic.horizon.2": "2.0",
                         "script.skinshortcuts": "1", "script.skinvariables": "1"}
        self.disabled = set()
        self.conditions = {"Window.IsActive(home)": True}
        self.skin = "skin.arctic.horizon.2"
        self.idle = 0
        self.builtins, self.log, self.dialogs, self.window = [], [], [], {}
        self.answers = []          # for yesno/select, in order; False/-1 when used up
        self.on_builtin = None
        self.waits_left = 100      # then Monitor says Kodi is closing

    def translate(self, path):
        for name in ("home", "profile", "skin"):
            path = path.replace("special://%s/" % name, "%s/%s/" % (self.root, name))
        return path

    def rpc(self, text):
        req = json.loads(text)
        method, p = req["method"], req["params"]
        result = "OK"
        if method == "Settings.GetSettingValue":
            result = {"value": self.settings.get(p["setting"])}
        elif method == "Settings.SetSettingValue":
            self.settings[p["setting"]] = p["value"]
            result = True
        elif method == "Addons.GetAddons":
            result = {"addons": [{"addonid": a, "version": v} for a, v in self.versions.items()]}
        elif method == "Addons.GetAddonDetails":
            result = {"addon": {"version": self.versions[p["addonid"]]}}
        elif method == "Addons.SetAddonEnabled":
            (self.disabled.discard if p["enabled"] else self.disabled.add)(p["addonid"])
        elif method == "Textures.GetTextures":
            result = {"textures": []}
        return json.dumps({"result": result})

    def condition(self, text):
        if "|" in text:
            return any(self.condition(t.strip()) for t in text.split("|"))
        name, _, arg = text.partition("(")
        arg = arg.rstrip(")")
        if name == "System.HasAddon":
            return arg in self.versions
        if name == "System.AddonIsEnabled":
            return arg in self.versions and arg not in self.disabled
        return bool(self.conditions.get(text))

    def info(self, label):
        if label.startswith("System.AddonVersion("):
            return self.versions.get(label[20:-1], "")
        return {"System.Memory(total)": "1888MB"}.get(label, "")

    def builtin(self, text):
        self.builtins.append(text)
        if self.on_builtin:
            self.on_builtin(text)

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)


def install(pack="script.jgrice.pack.firestick"):
    """Fresh fake Kodi with `pack` installed. Returns it; import packlib/prewarm afterwards."""
    kodi = Kodi(pack)
    for name in ("packlib", "prewarm", "failsafe", "service", "default"):
        sys.modules.pop(name, None)
    sys.path[:] = [p for p in sys.path if "home/addons" not in p]
    sys.path.insert(0, str(kodi.path))
    importlib.invalidate_caches()

    class Monitor:
        def abortRequested(self):
            return kodi.waits_left <= 0

        def waitForAbort(self, _seconds=0):
            kodi.waits_left -= 1
            return kodi.waits_left <= 0

    class Addon:
        def __init__(self, addon_id=pack):
            if addon_id not in kodi.versions or addon_id in kodi.disabled:
                raise RuntimeError("Unknown addon id")
            self.id = addon_id

        def getAddonInfo(self, key):
            return {"id": self.id, "name": "Justin's Pack", "path": str(kodi.root / "home/addons" / self.id),
                    "version": kodi.versions[self.id]}[key]

        def getSetting(self, _key):
            return ""

        def setSetting(self, key, value):
            pass

    class Dialog:
        def _ask(self, kind, args, default):
            kodi.dialogs.append((kind,) + args)
            return kodi.answers.pop(0) if kodi.answers else default

        def ok(self, *a, **k): return self._ask("ok", a, True)
        def yesno(self, *a, **k): return self._ask("yesno", a, False)
        def select(self, *a, **k): return self._ask("select", a, -1)
        def notification(self, *a, **k): kodi.dialogs.append(("notification",) + a)
        def textviewer(self, *a, **k): kodi.dialogs.append(("textviewer",) + a)

    class Progress:
        def create(self, *a): kodi.conditions["Window.IsVisible(extendedprogressdialog)"] = True
        def close(self): kodi.conditions["Window.IsVisible(extendedprogressdialog)"] = False
        def update(self, *a): pass
        def iscanceled(self): return False

    class Window:
        def __init__(self, _id): pass
        def getProperty(self, k): return kodi.window.get(k, "")
        def setProperty(self, k, v): kodi.window[k] = v

    class File:
        def __init__(self, path, mode="r"): self.f = open(kodi.translate(path), mode + "b")
        def read(self): return self.f.read().decode("utf-8")
        def readBytes(self, n=-1): return self.f.read(n)
        def close(self): self.f.close()

    def listdir(path):
        real = Path(kodi.translate(path))
        items = list(real.iterdir()) if real.is_dir() else []
        return [p.name for p in items if p.is_dir()], [p.name for p in items if p.is_file()]

    def delete(path):
        try:
            os.remove(kodi.translate(path))
            return True
        except OSError:
            return False

    modules = {
        "xbmc": dict(LOGINFO=1, LOGERROR=3, Monitor=Monitor, executeJSONRPC=kodi.rpc, executebuiltin=kodi.builtin,
                     getCondVisibility=kodi.condition, getInfoLabel=kodi.info, getSkinDir=lambda: kodi.skin,
                     getGlobalIdleTime=lambda: kodi.idle, getIPAddress=lambda: "10.0.0.2",
                     log=lambda msg, level=1: kodi.log.append((level, msg))),
        "xbmcaddon": dict(Addon=Addon),
        "xbmcgui": dict(Dialog=Dialog, DialogProgress=Progress, DialogProgressBG=Progress, Window=Window,
                        NOTIFICATION_INFO="info", NOTIFICATION_WARNING="warning"),
        "xbmcvfs": dict(translatePath=kodi.translate, exists=lambda p: os.path.exists(kodi.translate(p)),
                        mkdirs=lambda p: os.makedirs(kodi.translate(p), exist_ok=True),
                        listdir=listdir, delete=delete, File=File),
    }
    for name, members in modules.items():
        module = types.ModuleType(name)
        module.__dict__.update(members)
        sys.modules[name] = module
    return kodi
