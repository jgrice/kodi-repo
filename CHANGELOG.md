# Changelog

Pack versions apply to both packs (Fire Stick and PC) unless marked. Newest first.

## Pack 2.1.0 (2026-12-31)
Reliability audit.
- Pack updates apply their settings, and new home rows, without asking. The only question left: if you changed the home menu by hand and an update has new rows, it asks which to keep. "Never check for updates" is left alone.
- If POV or the skin goes missing or gets turned off, or Kodi falls back to another skin, the pack offers one **Repair** button at startup. Not now is remembered.
- One failing step can no longer stop the pack's background service, which is what installs updates. If a pack version can't start at all, it hands updates back to Kodi so the fixed version still arrives.
- An update check with no internet is retried half an hour later instead of the next day. A wrong device clock can't block updates any more.
- If Kodi doesn't install a new pack version two days in a row, the device says so. **Check for updates** then explains the usual cause (the pack was installed from a zip file, which Kodi never updates) and opens the repo to fix it.
- If Kodi starts before the internet is up, the home rows load again once it is, instead of staying empty.
- Files are replaced in one step, so a power cut or full storage can't leave POV, the skin or the home screen with half a file.
- Set up this device: no longer waits 5 minutes for itself when add-ons are still installing, and turns POV or the skin back on if they were disabled.
- The web server password check now also runs at every Kodi start.
- Device info shows the last update check.
- Repo: tests for the pack code; the watchdog runs daily, also checks the pack's POV and skin edits, icons, dependency versions and the published files, closes its own issue, and keeps GitHub from switching it off after 60 quiet days.

## Pack 2.0.1 (2026-12-28)
- POV updates no longer break the home screen. Kodi installed them at startup, while the home rows were loading from POV, so the rows failed and stayed empty.
- Updates to POV, the skin, the pack and other add-ons now install once a day while Kodi is idle, or from **Settings > Check for updates**. Kodi only shows a notice.
- After a POV or skin update, however it was installed, the pack puts its changes back (including the unreleased-movies filter) and reloads the home screen once.
- Check for updates now says which add-ons it updated.

## Pack 2.0.0 (2026-12-11)
Menus made to feel like one app (menu UI review). Choose **Apply** when asked: it resets the home screen.
- Home bar: Search, TV shows, Movies, Anime, Settings. The POV icon is gone; POV's own menu is in Settings > POV menu.
- Each tab ends in a **Browse** row with what used to be hidden behind pressing Up (genres, years, networks, because you watched; anime calendar and genres).
- Search asks Movies, TV shows, People or Collections, then opens the keyboard. Past searches are in the Search tab's **Recent searches** row.
- One Settings menu: the home bar item and the Settings tab's row have the same items in the same order and words, with real icons. New: POV menu. My Services is replaced by Sign in to TorBox / Trakt.
- Settings and This device come back after each action instead of closing; Back closes them.
- POV folder pages (genres, years, search history) use a plain list instead of tiles that all had the same icon. Lists have no ".." item; Back goes back.
- Dropped the Trending rows; Trending recent stays and now also fills the TV shows and Movies spotlight.
- Sentence case on every menu label and message.

## Pack 1.9.2 (2026-12-10)
- Fixed the unreleased-movies filter from 1.9.0, which hid nothing: POV keeps TMDb's status in a different place than the filter looked. It now also hides movies whose release date is after today (some are marked Released early). Restart Kodi once after applying the update.

## Pack 1.9.1, PC only (2026-12-10)
- Home screen with a mouse: the wheel moves between rows. Arctic Horizon 2 only lets the current row take the mouse, so pointing at another row did nothing. Hover to pick a poster; hover the last poster on the right to scroll the row along.
- Middle click goes back anywhere (in a home row: back to its start, again: the menu). The mouse's side back button already works.
- While a video plays: left click pauses or plays, right click opens the playback controls. Moving the mouse still shows the controls and the wheel still seeks.
- Makes sure Kodi's mouse input is on.
- New per-profile `skin_patches` (small edits to the skin's files, re-applied at every Kodi start after a skin update).

## Pack 1.9.0 (2026-12-10)
- **Trending Recent** row under TV Shows too (Trakt trending from this year and last year).
- Fixed new home rows never reaching devices: the update prompt now also resets the home menu when an update changed the home rows. 1.8.1's Movies row only showed after **Reset home screen**.
- POV browse lists hide movies that aren't released yet (TMDb status Rumored, Planned, In Production, Post Production). Coming Soon, search and your own lists still show them. Restart Kodi once after applying.

## Pack 1.8.1 (2026-12-05)
- New **Trending Recent** row under Movies: what's trending on Trakt from this year and last year.

## Pack 1.8.0 (2026-12-05)
- Fixed installing the pack on a new device: Magneto is no longer required. POV 6.10+ has its scrapers built in and Magneto was removed from its repo.
- Add-on updates install automatically (the pack set the wrong setting before).
- POV Smart Play: picking a show in a home row opens its next episode's sources. Next Episodes leaves out unaired episodes.
- Artwork: pre-loads only the images home rows draw; weekly idle cleanup of artwork unused for 30 days; Clear caches can also clear Kodi's artwork.
- New **This device** menu: device info, phone remote (Kore / Yatse, password protected), sound output (TV or soundbar passthrough). The web server is never left on without a password.
- Fire Stick: Dolby Vision plays as HDR10, 1 s pause after a refresh-rate switch, old add-on zips capped at 50 MB. Restart Kodi once after applying.
- Repo: weekly upstream watchdog GitHub Action.

## Pack 1.7.1 (2026-11-29)
- POV hides Dolby Vision files that have no HDR fallback. They played green/purple on TVs without Dolby Vision. DV files with an HDR10 base still show.

## Pack 1.7.0 (2026-11-29)
- First-run setup waits for every add-on to finish installing, then applies settings, home screen and skin in an order that never reloads the skin under a prompt. Shows progress while it works.

## Pack 1.6.7 (2026-11-29)
- Check for updates waits for Kodi's repository check before reporting the result.

## Pack 1.6.6 (2026-11-29)
- The home screen opens on TV Shows.
- Removed the folder rows under Search, POV and Settings.

## Pack 1.6.5 (2026-11-29)
- Check for updates shows progress and the result.
- Reset home screen asks for confirmation.

## Pack 1.6.4 (2026-11-29)
- Fixed hover rows not loading for custom home groups.

## Pack 1.6.3 (2026-11-29)
- Anime on the home bar.
- Coming Soon row; Fire Stick gets the full Movies rows.

## Pack 1.6.2 (2026-11-29)
- More TV rows, including New Shows; Fire Stick gets the full list.

## Pack 1.6.1 (2026-11-29)
- Fire Stick: Fast-forward opens the context menu when nothing is playing.

## Pack 1.6.0 (2026-11-29)
- UI cleanup.

## Pack 1.5.6 (2026-11-29)
- Search, POV and Settings show their POV menu as a row on hover.

## Pack 1.5.5 (2026-11-29)
- Home bar order: Search, POV, TV Shows, Movies, then settings.

## Pack 1.5.4 (2026-11-28)
- POV main menu on the home bar.

## Pack 1.5.3 (2026-11-28)
- Search, Settings, Kodi Settings and Justin's Pack get their own home screen rows.

## Pack 1.5.2 (2026-11-28)
- Fire Stick keymap: long-press Select or the Menu button opens the context menu.

## Pack 1.5.1 (2026-11-28)
- Kodi Settings on the home menu and in the pack menu.
- The install page also links the pack zips, for Install from zip file.

## Pack 1.5.0 (2026-11-28)
- Lighter Fire Stick skin settings.
- Guard for POV's fast mode setting.
- More options in the pack menu.

## Pack 1.4.0 (2026-11-28)
- Watched and finished items stay in POV widgets.

## Pack 1.3.9 (2026-11-28)
- Widget artwork pre-loads while Kodi is idle.
- Fire Stick: smaller POV images.

## Pack 1.3.8 (2026-11-28)
- POV results show uncached torrents.

## Pack 1.3.7 (2026-11-25)
- POV results always include 4K.

## Pack 1.3.6 (2026-11-25)
- Justin's Pack item on the home menu.

## Pack 1.3.5 (2026-11-25)
- POV folder view set by writing Skin Variables' file directly.

## Pack 1.3.4 (2026-11-25)
- Next episodes sorted by air date.
- POV menus use the Square Wall view.

## Pack 1.3.3 (2026-11-25)
- Settings item opens POV's Settings menu.
- Hid the skin's duplicate search icon.

## Pack 1.3.2 (2026-11-25)
- POV Settings on the home menu and in the pack menu.

## Pack 1.3.1 (2026-11-25)
- Sign-in walks through TorBox, then Trakt.

## Pack 1.3.0 (2026-11-25)
- Fire Stick performance and playback defaults: cache sized to RAM, smaller artwork, refresh-rate matching.

## Pack 1.2.0, repository 1.2.2 (2026-11-25)
- Device setup pops up automatically after the pack installs.
- The repository points Kodi at kodifitzwell's repo (POV, Magneto) and Hooty's repo (Arctic Horizon 2) directly, instead of mirroring them.

## Pack 1.1.0, repository 1.1.3 (2026-11-25)
- Arctic Horizon 2 with a POV home screen in both packs.
- Kodi reads repository data from raw.githubusercontent.com; Kodi on Windows couldn't read the checksum from GitHub Pages.

## Pack 1.0.0, repository 1.0.0 (2026-11-25)
- First release: separate Fire Stick and PC packs that install POV and Magneto.
- TorBox / Trakt sign-in shortcut.
