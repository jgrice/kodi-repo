# Justin's Kodi Repo

A personal Kodi repository. One install sets up a lean streaming build: **POV** (with Magneto scrapers), the **Arctic Horizon 2** skin with a POV home screen, and tuned settings for each device type. Built for Kodi 21 (Omega).

## Quick start

On a fresh Kodi 21 install:

1. **Settings > System > Add-ons**: turn on **Unknown sources** and accept the warning.
2. **Settings > File manager > Add source**: enter `https://jgrice.github.io/kodi-repo/` and name it `jgrice`.
3. **Add-ons > Install from zip file > jgrice >** `repository.jgrice-x.y.z.zip`. Wait for "Add-on installed".
4. **Add-ons > Install from repository > Justin's Kodi Repo > Program add-ons >** **Justin's Pack (Fire Stick)** or **Justin's Pack (PC)** **> Install**. Kodi downloads POV, Magneto, Arctic Horizon 2 and their helpers. This takes a minute or two.
5. When the **Welcome! Set up this device now?** prompt appears, choose **Set up**. The skin switches to Arctic Horizon 2 and the home screen appears.
6. At **Sign in to TorBox and Trakt?**, choose **Sign in** and scan each QR code with your phone, or choose **Later**.
7. Fire Stick only: restart Kodi once when asked.

If the Welcome prompt doesn't appear, open **Settings** on the home bar and choose **Set up this device**.

## The packs

| Add-on | For | What setup applies |
|---|---|---|
| `script.jgrice.pack.firestick` | Fire TV Stick | Video cache sized to RAM (64 MB up to 1.2 GB RAM, 128 MB up to 2.4 GB, else 256 MB), smaller artwork, refresh-rate matching, lighter skin options (no blur, crop or background video), Kodi's version-check add-on off, a remote keymap (Menu, long-press Select or Fast-forward opens the context menu) |
| `script.jgrice.pack.pc` | Windows PC | 512 MB video cache |
| `repository.jgrice` | Both | This repo, plus kodifitzwell's repo (POV, Magneto) and Hooty's repo (Arctic Horizon 2 and its helpers), so those update from their own sources |

Both packs share the same home screen: Search, POV, TV Shows, Movies, Anime and Settings, with POV widget rows under TV Shows, Movies and Anime.

Both packs also set English audio, subtitles off, POV resume and next-episode prompts, all qualities up to 4K, uncached torrents shown, and Dolby Vision files without an HDR fallback hidden (they play green/purple on TVs without Dolby Vision).

## Using it

The **Settings** item on the home bar opens the pack menu: POV settings, TorBox / Trakt sign-in, Kodi settings, clear caches, check for updates, set up this device, and reset home screen.

**Updates:** Kodi installs new pack versions automatically. To check now, use **Settings > Check for updates now**. After an update, the pack asks once whether to apply its new settings. Your home screen is left as is. Pack zips are also on the `jgrice` source, for **Install from zip file** on a device that can't update.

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
docs/                         generated; served by GitHub Pages, read by Kodi
```

`settings.json` keys:

| Key | What it does |
|---|---|
| `label` | Device name shown in prompts |
| `cache_by_ram` | Size Kodi's video cache from the device's RAM |
| `settings` | Kodi settings (Kodi 21 ids), applied through JSON-RPC |
| `alternatives` | Fallback values for settings whose valid values differ between Kodi builds |
| `pov` | POV settings (never secrets) |
| `skin` | Arctic Horizon 2 skin strings and bools |
| `disable_addons` | Add-ons to turn off |
| `advancedsettings` | Written to `userdata/advancedsettings.xml`, unless a file the pack didn't write is already there |
| `keymap` | Remote keymap, written to its own `keymaps/jgrice-pack.xml` |

The home screen is defined by the Skin Shortcuts files in `src/_shared/home/`: `mainmenu` is the home bar, `movies`/`tvshows` are the shortcut rows and `movies-1`/`tvshows-1` are the widget rows. Each item's `<action>` is a POV path.

To release a change:

1. Edit the pack (or `_shared/` for both).
2. Bump `version=` in each changed pack's `addon.xml`.
3. Add an entry to [CHANGELOG.md](CHANGELOG.md).
4. Run `python build.py`, then commit and push to `main`.

Devices pick up the new version on their next update check and install any newly listed add-ons. Removing an add-on from `<requires>` doesn't uninstall it from devices.

## Hosting

GitHub Pages serves `docs/` from `main` at `https://jgrice.github.io/kodi-repo/`. That page is what Kodi's File manager browses. Kodi reads `addons.xml`, its checksum and the zips from `raw.githubusercontent.com` instead (set by `data_url` in `config.json`), because Kodi on Windows failed to read the checksum from Pages. If you rename the repo, update both URLs in `config.json` and rebuild.
