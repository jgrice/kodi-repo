"""Tests for the pack code and files, on a fake Kodi (kodi_stub). Run: python -m unittest discover tests"""
import importlib
import json
import os
import re
import sys
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kodi_stub  # noqa: E402

SRC = kodi_stub.SRC
PACKS = [p.name for p in sorted(SRC.glob("script.jgrice.pack.*"))]
POV_FILE = "class Movies:\n\tdef build(self, meta):\n\t\tfor _ in (1,):\n%s\t\t\treturn meta\n"


class PackTest(unittest.TestCase):
    pack = PACKS[0]

    def setUp(self):
        self.kodi = kodi_stub.install(self.pack)
        self.addCleanup(self.kodi.close)
        self.packlib = importlib.import_module("packlib")
        self.prewarm = importlib.import_module("prewarm")

    def put(self, path, text):
        real = Path(self.kodi.translate(path))
        real.parent.mkdir(parents=True, exist_ok=True)
        real.write_bytes(text.encode())
        return real

    def errors(self):
        return [m for level, m in self.kodi.log if level == 3]

    def loop(self, **kw):
        return self.prewarm.Loop(sys.modules["xbmc"].Monitor(), **kw)


class Files(PackTest):
    def test_write_creates_folder_and_keeps_line_endings(self):
        self.assertTrue(self.packlib.write_text("special://profile/a/b.txt", "x\r\ny\n"))
        self.assertEqual(self.packlib.read_text("special://profile/a/b.txt"), "x\r\ny\n")

    def test_failed_write_leaves_old_file(self):
        real = self.put("special://profile/a.txt", "old")
        with mock.patch("os.replace", side_effect=OSError("full")):
            self.assertFalse(self.packlib.write_text("special://profile/a.txt", "new"))
        self.assertEqual(real.read_text(), "old")
        self.assertEqual(os.listdir(real.parent), ["a.txt"])

    def test_unreadable_file_is_none(self):
        self.put("special://profile/a.txt", "x").write_bytes(b"\xff\xfe\xff")
        self.assertIsNone(self.packlib.read_text("special://profile/a.txt"))

    def test_damaged_viewtypes_file_is_rewritten(self):
        for bad in ("{oops", "[]", '{"plugin.video.pov": null}'):
            real = self.put(self.packlib.VIEWTYPES_FILE, bad)
            self.assertTrue(self.packlib.set_pov_folder_view())
            self.assertEqual(json.loads(real.read_text())["plugin.video.pov"]["none"], "501")

    def test_user_advancedsettings_is_kept(self):
        real = self.put("special://profile/advancedsettings.xml", "<advancedsettings/>")
        self.assertFalse(self.packlib.write_advancedsettings(self.packlib.load_config()))
        self.assertEqual(real.read_text(), "<advancedsettings/>")

    def test_home_layout_drops_old_rows_and_fills_pack_id(self):
        old = self.put(self.packlib.SHORTCUTS_DATA + "skin.arctic.horizon.2-gone.DATA.xml", "x")
        self.packlib.install_home_layout()
        self.assertFalse(old.exists())
        menu = self.packlib.read_text(self.packlib.SHORTCUTS_DATA + "skin.arctic.horizon.2-mainmenu.DATA.xml")
        self.assertIn("RunScript(%s)" % self.pack, menu)
        self.assertFalse(self.packlib.home_layout_changed())


class PovPatch(PackTest):
    def test_patch_is_added_once_and_replaces_older(self):
        text = POV_FILE % self.packlib.UNRELEASED_ANCHOR
        once = self.packlib.patch_unreleased(text)
        self.assertIn(self.packlib.UNRELEASED_LINE, once)
        self.assertEqual(self.packlib.patch_unreleased(once.replace(" v2", "")), once)

    def test_changed_pov_is_left_alone(self):
        real = self.put(self.packlib.POV_MOVIES_PY, POV_FILE % "")
        self.assertFalse(self.packlib.ensure_pov_hides_unreleased())
        self.assertEqual(real.read_text(), POV_FILE % "")

    def test_result_that_does_not_compile_is_refused(self):
        self.assertIsNone(self.packlib.patch_unreleased("def broken(:\n" + self.packlib.UNRELEASED_ANCHOR))


class Updates(PackTest):
    def setUp(self):
        super().setUp()
        self.kodi.idle = 999
        self.runs = []
        self.patch("install_updates", lambda *a, **k: self.runs.append(1))
        self.patch("latest_pack_version", lambda: "9.9.9")

    def patch(self, name, value):
        p = mock.patch.object(self.packlib, name, value)
        p.start()
        self.addCleanup(p.stop)

    def test_runs_once_a_day_even_when_setup_was_declined(self):
        # No addon_data folder yet: the time stamp must still be saved.
        self.loop().update()
        self.loop().update()
        self.assertEqual(len(self.runs), 1)

    def test_offline_does_not_use_up_the_day(self):
        self.patch("latest_pack_version", lambda: None)
        loop = self.loop()
        loop.update()
        self.assertEqual((self.runs, self.prewarm.last_run(self.packlib.UPDATE_STAMP)), ([], 0.0))
        self.patch("latest_pack_version", lambda: "9.9.9")
        loop.update()  # too soon
        self.assertEqual(self.runs, [])
        loop.next_update_try = 0
        loop.update()
        self.assertEqual(len(self.runs), 1)

    def test_stamp_from_the_future_is_ignored(self):
        self.packlib.write_text(self.packlib.UPDATE_STAMP, str(time.time() + 1e7))
        self.loop().update()
        self.assertEqual(len(self.runs), 1)

    def test_never_check_is_respected(self):
        self.kodi.settings["general.addonupdates"] = 2
        self.loop().update()
        self.assertEqual(self.runs, [])

    def test_stuck_pack_is_reported_once_on_the_second_miss(self):
        for expected in (0, 1, 1):
            self.packlib.warn_if_stuck("10.0.0")
            self.assertEqual(len(self.kodi.dialogs), expected)

    def test_one_failing_step_does_not_stop_the_others(self):
        self.patch("reload_after_update", mock.Mock(side_effect=ValueError("boom"), __name__="x"))
        self.kodi.waits_left = 5
        self.prewarm.loop(sys.modules["xbmc"].Monitor())
        self.assertEqual(len(self.runs), 1)
        self.assertIn("boom", self.errors()[0])


class InstallUpdates(PackTest):
    def test_setting_is_put_back_and_changes_reported(self):
        def updated(text):
            if text == "UpdateAddonRepos":
                self.assertEqual(self.kodi.settings["general.addonupdates"], 0)
                self.kodi.versions["plugin.video.pov"] = "1.1"
        self.kodi.on_builtin = updated
        self.packlib.note_loaded_versions()
        changed = self.packlib.install_updates(sys.modules["xbmc"].Monitor(), 2, 2, 20)
        self.assertEqual(changed, {"plugin.video.pov": "1.1"})
        self.assertEqual(self.kodi.settings["general.addonupdates"], 1)
        self.kodi.on_builtin = None
        self.assertTrue(self.packlib.reload_after_update())
        self.assertFalse(self.packlib.reload_after_update())
        self.assertEqual(self.kodi.builtins.count("ReloadSkin()"), 1)

    def test_no_reload_while_pov_is_being_replaced_or_playing(self):
        self.packlib.note_loaded_versions()
        del self.kodi.versions["plugin.video.pov"]
        self.assertFalse(self.packlib.reload_after_update())
        self.kodi.versions["plugin.video.pov"] = "1.1"
        self.kodi.conditions["Player.HasMedia"] = True
        self.assertFalse(self.packlib.reload_after_update())
        self.kodi.conditions["Player.HasMedia"] = False
        self.assertTrue(self.packlib.reload_after_update())


class OfflineStart(PackTest):
    def test_rows_refresh_once_when_internet_comes_up(self):
        loop = self.loop(started_online=False)
        with mock.patch.object(self.packlib, "online", side_effect=[False, True]) as online:
            loop.reload_rows_when_online()
            self.assertEqual(self.kodi.builtins, [])
            self.kodi.conditions["Player.HasMedia"] = True
            loop.reload_rows_when_online()
            self.assertEqual(self.kodi.builtins, [])
            self.kodi.conditions["Player.HasMedia"] = False
            loop.reload_rows_when_online()
            loop.reload_rows_when_online()
        self.assertEqual(len(self.kodi.builtins), 1)
        self.assertEqual(online.call_count, 2)


class Setup(PackTest):
    def test_waits_for_missing_addons_without_blocking_itself(self):
        del self.kodi.versions["script.skinvariables"]
        real_wait = self.packlib.wait_until

        def wait(condition, **kw):
            self.kodi.versions["script.skinvariables"] = "1"  # Kodi finishes installing
            return real_wait(condition, **kw)
        with mock.patch.object(self.packlib, "wait_until", wait):
            self.assertTrue(self.packlib.set_up_device(confirm=False))
        self.assertTrue(self.packlib.setup_done())

    def test_turns_a_disabled_pov_back_on(self):
        self.kodi.disabled.add("plugin.video.pov")
        self.assertTrue(self.packlib.set_up_device(confirm=False))
        self.assertEqual(self.kodi.disabled, {"service.xbmc.versioncheck"})
        self.assertFalse([d for d in self.kodi.dialogs if "could not be set" in str(d)])


class AfterUpdate(PackTest):
    def setUp(self):
        super().setUp()
        self.packlib.install_home_layout()
        self.packlib.write_text(self.packlib.FIRST_RUN_MARKER, "1.0")
        for name in ("switch_to_skin", "wait_for_skin"):
            p = mock.patch.object(self.packlib, name, return_value=True)
            p.start()
            self.addCleanup(p.stop)

    def questions(self):
        return [d for d in self.kodi.dialogs if d[0] != "notification"]

    def test_applies_without_asking(self):
        self.packlib.apply_updated_settings()
        self.assertEqual(self.questions(), [])
        self.assertEqual(self.kodi.settings["filecache.readfactor"], 600)
        self.assertEqual(self.packlib.applied_version(), self.packlib.VERSION)

    def test_never_check_stays(self):
        self.kodi.settings["general.addonupdates"] = 2
        self.packlib.apply_updated_settings()
        self.assertEqual(self.kodi.settings["general.addonupdates"], 2)

    def test_new_rows_replace_an_untouched_menu_silently(self):
        self.packlib.write_text(self.packlib.HOME_MARKER, "older layout")
        self.packlib.apply_updated_settings()
        self.assertEqual(self.questions(), [])
        self.assertFalse(self.packlib.home_layout_changed())

    def test_new_rows_ask_before_replacing_an_edited_menu(self):
        self.packlib.write_text(self.packlib.HOME_MARKER, "older layout")
        menu = self.packlib.SHORTCUTS_DATA + "skin.arctic.horizon.2-mainmenu.DATA.xml"
        self.packlib.write_text(menu, "mine")
        self.packlib.apply_updated_settings()  # answers "Keep mine"
        self.assertEqual(len(self.questions()), 1)
        self.assertEqual(self.packlib.read_text(menu), "mine")

    def test_fingerprint_is_added_only_to_an_untouched_menu(self):
        os.remove(self.kodi.translate(self.packlib.HOME_FILES_MARKER))
        menu = self.packlib.SHORTCUTS_DATA + "skin.arctic.horizon.2-mainmenu.DATA.xml"
        original = self.packlib.read_text(menu)
        self.packlib.write_text(menu, "mine")
        self.packlib.note_home_files()
        self.assertTrue(self.packlib.home_edited())
        self.packlib.write_text(menu, original)
        self.packlib.note_home_files()
        self.assertFalse(self.packlib.home_edited())


class Repair(PackTest):
    def setUp(self):
        super().setUp()
        self.kodi.waits_left = 10000

        def rpc_skin(text, rpc=self.kodi.rpc):
            answer = rpc(text)
            self.kodi.skin = self.kodi.settings.get("lookandfeel.skin", self.kodi.skin)
            return answer
        sys.modules["xbmc"].executeJSONRPC = rpc_skin
        self.monitor = sys.modules["xbmc"].Monitor()

    def test_healthy_device_is_left_alone(self):
        self.packlib.offer_repair(self.monitor)
        self.assertEqual(self.kodi.dialogs, [])

    def test_puts_the_skin_and_pov_back(self):
        self.kodi.skin = "skin.estuary"
        self.kodi.disabled.add("plugin.video.pov")
        self.kodi.answers = [True]
        self.packlib.offer_repair(self.monitor)
        self.assertEqual(self.packlib.home_problem(), "")
        self.assertEqual(len(self.kodi.dialogs), 1)

    def test_installs_a_missing_addon(self):
        del self.kodi.versions["plugin.video.pov"]
        self.kodi.on_builtin = lambda t: t == "InstallAddon(plugin.video.pov)" and self.kodi.versions.update(
            {"plugin.video.pov": "1.1"})
        self.kodi.answers = [True]
        self.packlib.offer_repair(self.monitor)
        self.assertEqual(self.packlib.home_problem(), "")

    def test_declined_is_asked_once_until_fixed(self):
        self.kodi.skin = "skin.estuary"
        self.packlib.offer_repair(self.monitor)
        self.packlib.offer_repair(self.monitor)
        self.assertEqual(len(self.kodi.dialogs), 1)
        self.kodi.skin = "skin.arctic.horizon.2"
        self.packlib.offer_repair(self.monitor)
        self.kodi.skin = "skin.estuary"
        self.packlib.offer_repair(self.monitor)
        self.assertEqual(len(self.kodi.dialogs), 2)


class Service(PackTest):
    def run_file(self, name):
        exec(compile((self.kodi.path / name).read_text(), name, "exec"), {"__name__": "__main__"})

    def test_reaches_the_update_loop_when_a_startup_step_fails(self):
        self.packlib.mark_setup_done()
        with mock.patch.object(self.packlib, "ensure_skin_patches", side_effect=ValueError("boom")), \
                mock.patch.object(self.packlib, "online", return_value=True), \
                mock.patch.object(self.prewarm, "loop") as loop:
            self.run_file("service.py")
        loop.assert_called_once()

    def test_broken_pack_hands_updates_back_to_kodi(self):
        sys.modules.pop("packlib")
        (self.kodi.path / "packlib.py").write_text("def broken(:\n")
        self.run_file("service.py")
        self.assertEqual(self.kodi.settings["general.addonupdates"], 0)
        self.assertIn("UpdateAddonRepos", self.kodi.builtins)

    def test_broken_pack_menu_says_so(self):
        sys.modules.pop("packlib")
        (self.kodi.path / "packlib.py").write_text("def broken(:\n")
        with self.assertRaises(SystemExit):
            self.run_file("default.py")
        self.assertEqual(self.kodi.dialogs[0][0], "ok")

    def test_failsafe_respects_never_check(self):
        sys.modules.pop("packlib")
        (self.kodi.path / "packlib.py").write_text("def broken(:\n")
        self.kodi.settings["general.addonupdates"] = 2
        self.run_file("service.py")
        self.assertEqual(self.kodi.settings["general.addonupdates"], 2)


class PackFiles(unittest.TestCase):
    def test_settings_json(self):
        for pack in PACKS:
            cfg = json.loads((SRC / pack / "settings.json").read_text())
            self.assertTrue(cfg["label"] and cfg["settings"] and cfg["pov"])
            self.assertEqual(cfg["settings"]["general.addonupdates"], 1)
            for key in ("keymap", "advancedsettings"):
                if cfg.get(key):
                    ET.fromstring(cfg[key])
            for value in cfg["pov"].values():
                self.assertIsInstance(value, str)

    def test_home_files_are_valid_xml(self):
        for f in (SRC / "_shared/home").glob("*.xml"):
            ET.parse(f)

    def test_settings_row_matches_settings_menu(self):
        kodi = kodi_stub.install(PACKS[0])
        self.addCleanup(kodi.close)
        packlib = importlib.import_module("packlib")
        row = ET.parse(SRC / "_shared/home/skin.arctic.horizon.2-settings.DATA.xml")
        items = [(s.findtext("label"), s.findtext("action")) for s in row.iter("shortcut")]
        self.assertEqual(items, [(label, "RunScript({PACK_ID},%s)" % action)
                                 for label, action, _, _ in packlib.SETTINGS])

    def test_every_pack_version_has_a_changelog_entry(self):
        versions = {p: ET.parse(SRC / p / "addon.xml").getroot().get("version") for p in PACKS}
        log = (SRC.parent / "CHANGELOG.md").read_text(encoding="utf-8")
        for pack, version in versions.items():
            self.assertRegex(log, r"(?m)^## Pack %s\b" % re.escape(version), pack)


if __name__ == "__main__":
    unittest.main()
