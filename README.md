# Justin's Kodi Repo

A personal Kodi repository. One install sets up a lean streaming build: **POV** (scrapers built in), the **Arctic Horizon 2** skin with a POV home screen, and tuned settings for each device type. Built for Kodi 21 (Omega).

## Quick start

On a fresh Kodi 21 install:

1. **Settings > System > Add-ons**: turn on **Unknown sources** and accept the warning.
2. **Settings > File manager > Add source**: enter `https://jgrice.github.io/kodi-repo/` and name it `jgrice`.
3. **Add-ons > Install from zip file > jgrice >** `repository.jgrice-x.y.z.zip`. Wait for "Add-on installed".
4. **Add-ons > Install from repository > Justin's Kodi Repo > Program add-ons >** **Justin's Pack (Fire Stick)** or **Justin's Pack (PC)** **> Install**. Kodi downloads POV, Arctic Horizon 2 and their helpers. This takes a minute or two.
5. When the **Welcome! Set up this device now?** prompt appears, choose **Set up**. The skin switches to Arctic Horizon 2 and the home screen appears.
6. At **Sign in to TorBox and Trakt?**, choose **Sign in** and scan each QR code with your phone, or choose **Later**.
7. Fire Stick only: restart Kodi once when asked.

If the Welcome prompt doesn't appear, open **Add-ons > Program add-ons > Justin's Pack** and choose **Set up this device**.

## The packs

| Add-on | For | What setup applies |
|---|---|---|
| `script.jgrice.pack.firestick` | Fire TV Stick | Video cache sized to RAM (64 MB up to 1.2 GB RAM, 128 MB up to 2.4 GB, else 256 MB), smaller artwork, refresh-rate matching with a 1 s pause, Dolby Vision played as HDR10 (the TV has no Dolby Vision), at most 50 MB of old add-on zips, lighter skin options (no blur, crop or background video), Kodi's version-check add-on off, a remote keymap (Menu, long-press Select or Fast-forward opens the context menu) |
| `script.jgrice.pack.pc` | Windows PC | 512 MB video cache, a mouse keymap (wheel moves between home rows, middle click = Back, click to pause video), a skin patch so hovering the last poster scrolls a home row |
| `repository.jgrice` | Both | This repo, plus kodifitzwell's repo (POV) and Hooty's repo (Arctic Horizon 2 and its helpers), so those update from their own sources |

Both packs share the same home screen: Search, TV shows, Movies, Anime and Settings. TV shows, Movies and Anime have POV rows, ending in a **Browse** row (genres, years, networks and the like). Search asks what to search, then opens the keyboard; its **Recent searches** row has past searches. POV's folder pages use a plain list, and lists have no ".." item (use Back).

Both packs also set English audio, subtitles off, add-on updates installed by the pack instead of at startup, POV resume and next-episode prompts, all qualities up to 4K, uncached torrents shown, and Dolby Vision files without an HDR fallback hidden (they play green/purple on TVs without Dolby Vision). Picking a show in a home row goes straight to its next episode's sources (POV Smart Play), and Next Episodes leaves out episodes that haven't aired yet. POV's browse lists (Trending, Popular, genres and the like) leave out movies that aren't released yet (TMDb status Rumored, Planned, In Production or Post Production, or a release date after today); Coming Soon, search and your own lists still show them. POV has no setting for this, so the pack adds a line to POV's movie list code and puts it back after a POV update. If POV already loaded its movie lists, that takes effect from the next Kodi start.

While Kodi sits idle, the pack pre-loads the home rows' posters, and once a week removes artwork that hasn't been shown for 30 days (Kodi never cleans its artwork cache by itself). If Kodi started before the internet was up, the home rows load again once it is.

## Using it

The **Settings** item on the home bar opens the Settings menu (the same items are the Settings tab's row): sign in to TorBox / Trakt, **This device**, POV settings, POV menu (POV's own menus and tools), Kodi settings, check for updates, clear caches (POV's, plus Kodi's artwork if you choose), set up this device, and reset home screen. After each one the menu comes back; Back closes it.

**This device** has:
- **Device info**: versions, RAM and video cache, free storage, artwork count, IP address, sign-in status.
- **Phone remote**: turns on Kodi's web server for the Kore or Yatse phone apps, always with a password generated on the device, and shows the address and password to enter. If the web server is ever on without a password, the pack adds one.
- **Sound output**: TV speakers (Kodi decodes everything, the default) or soundbar/receiver (Dolby Digital and DD+/Atmos passed through over HDMI).

**Updates:** the pack installs updates for itself, POV, the skin and every other add-on once a day, after Kodi has sat idle for 3 minutes. Kodi itself only shows a notice: when it installed updates at startup, POV was replaced while the home rows were loading, which left them empty. After a POV or skin update the home screen reloads once. To update now, use **Settings > Check for updates**. After a pack update, its new settings apply by themselves, which overwrites Kodi and POV settings the pack also sets. New home rows arrive the same way, but if you changed the home menu by hand, the pack asks which to keep. If a check finds no internet, it tries again half an hour later. If the pack's own code can't start, it hands updates back to Kodi so a fixed version still arrives.

**Repair:** if POV or the skin goes missing or gets turned off, or Kodi falls back to another skin, the pack offers to put the home screen back at the next start. Choose **Not now** if you did it on purpose; it won't ask again about that.

Pack zips are also on the `jgrice` source, but only as a last resort: Kodi never updates a pack that was installed with **Install from zip file**. Install it from **Justin's Kodi Repo** afterwards and it updates again. A device where new versions don't install says so.

## Making changes

```
src/
  repository.jgrice/          the repo add-on (bump its version when you change it)
  script.jgrice.pack.<device>/
    addon.xml                 <requires> is the add-on set; version= is the pack version
    settings.json             the device profile (keys below)
    home/                     optional: replaces shared home files of the same name
  _shared/                    copied into every pack: setup logic, pack menu, services, home layout
build.py                      builds src/ into docs/
tools/check_upstream.py       checks upstream still has what the packs need (run daily by GitHub Actions)
tests/                        tests for the pack code, on a small fake Kodi
docs/                         generated; served by GitHub Pages, read by Kodi
```

`settings.json` keys:

| Key | What it does |
|---|---|
| `label` | Device name shown in prompts |
| `cache_by_ram` | Size Kodi's video cache from the device's RAM |
| `settings` | Kodi settings (Kodi 21 ids), applied through JSON-RPC |
| `optional_settings` | Kodi settings to try; if a Kodi build hides one, it's only logged |
| `alternatives` | Fallback values for settings whose valid values differ between Kodi builds |
| `pov` | POV settings (never secrets) |
| `skin` | Arctic Horizon 2 skin strings and bools |
| `disable_addons` | Add-ons to turn off |
| `advancedsettings` | Written to `userdata/advancedsettings.xml`, unless a file the pack didn't write is already there |
| `keymap` | Remote or mouse keymap, written to its own `keymaps/jgrice-pack.xml` |
| `skin_patches` | Text edits to Arctic Horizon 2's files (`file`, `find`, `replace`), re-applied at every Kodi start; skipped if the skin changed |

The home screen is defined by the Skin Shortcuts files in `src/_shared/home/`: `mainmenu` is the home bar, `movies`/`tvshows`/`anime`/`search`/`settings` are each tab's Browse row (also opened by pressing Up), and the `-1` files are the poster rows. `skin.arctic.horizon.2.properties` sets each tab's spotlight and turns on its Browse row. Each item's `<action>` is a POV path or a `RunScript({PACK_ID},<action>)` from `packlib.SETTINGS`; keep the `settings` file and `packlib.SETTINGS` in step.

To release a change:

1. Edit the pack (or `_shared/` for both).
2. Bump `version=` in each changed pack's `addon.xml`.
3. Add an entry to [CHANGELOG.md](CHANGELOG.md).
4. Run `python -m unittest discover tests`, `python tools/check_upstream.py` and `python build.py`.
5. Commit to a branch, open a pull request, and merge when its check passes. `main` is live: devices install from it, so it is protected and only takes commits whose check passed.

A GitHub Action (`.github/workflows/watchdog.yml`) runs on every pull request, every push to `main` and every day. It fails if:
- a pack test fails, or `docs/` doesn't match `src/`
- a pack changed without a new version (devices would never get it)
- an add-on the packs need is gone from every repo, or too old
- a POV setting, menu path or sign-in key the packs use is gone from the current POV
- the pack's edits no longer fit the current POV or Arctic Horizon 2, or a skin icon or option is gone
- the published files aren't what `docs/` holds (daily run)

A failed run opens an issue, which closes when the check passes again.

Devices pick up the new version on their next update check and install any newly listed add-ons. Removing an add-on from `<requires>` doesn't uninstall it from devices.

## Hosting

GitHub Pages serves `docs/` from `main` at `https://jgrice.github.io/kodi-repo/`. That page is what Kodi's File manager browses. Kodi reads `addons.xml`, its checksum and the zips from `raw.githubusercontent.com` instead (set by `data_url` in `config.json`), because Kodi on Windows failed to read the checksum from Pages. If you rename the repo, update both URLs in `config.json` and rebuild.
