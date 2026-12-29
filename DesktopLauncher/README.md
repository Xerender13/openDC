# openDC Launcher (desktop)

A desktop launcher for openDC that installs and runs everything **without Docker**: the game client, the
emulator, a portable Python and a portable PostgreSQL. One window for Windows 10/11 (`openDC Launcher.exe`) and
Linux (an AppImage that runs on any x86_64 distro). Electron 45, no npm packages; the database work goes through
a small Python helper run by the portable Python.

This is a separate program from `Launcher/` (the Go `DriftCityLauncher` that starts the client). The desktop
launcher calls `DriftCityLauncher` to start the game, exactly as `launch.sh` / `launch.bat` do.

Texts: Portuguese, English and Russian. The first start picks the system's language (English when it is none of
those); Settings > Language changes it.

## What it does

- **Install** (DOWNLOAD button): the client from the Google Drive links in the root `README.md` (2016 or 2011), the
  openDC server from this repository (the `main` zip), Python 3.12 (python-build-standalone) with `pg8000`, and
  PostgreSQL 17 (theseus-rs/postgresql-binaries). It creates the database from `Emulator/db/postgres` and copies the
  client's tables (`python -m tools.client_setup`). "I already have openDC in a folder" adopts an existing install.
- **Database and server** start with the launcher (`python -m dcemu -q`, hidden, ports and passwords from
  `emulator.ini`) and stop when it closes. Closing the launcher also closes the game. While the game is open the
  launcher goes to the system tray (or minimizes; Settings > Server) and comes back when the game closes.
- **Updates**, checked every time it opens:
  - emulator: new commits on `main` (the commit list is shown; Update downloads the zip and copies `Emulator/` and
    `Launcher/`, keeping a copy of the old `emulator.ini` as `emulator.ini.before-update`);
  - client: the README's Drive link for the installed client changed (the new client replaces the old one; the
    player's `goption.ini` and `DriftCityLauncher.ini` are kept);
  - the launcher itself: a GitHub release on this repository tagged `launcher-vX.Y.Z` with the assets
    `openDC-Launcher-X.Y.Z-x86_64.AppImage` and `openDC-Launcher-X.Y.Z-Windows.zip` (the files `build.sh` makes).
    The AppImage replaces itself; on Windows a small script copies the new folder over after the launcher exits.
- **Accounts**: list, create, delete, password, GM (`adminlist.txt`), ban, G Coin; per character: rename, level
  (control port, server on), Mito, cars and inventory, give a car / item (control port), delete. Each field saves by
  itself (Enter or leaving the field). Export an
  account (with all its characters) or one character to a `.json` file and import it on another install (Windows
  and Linux alike, same client only). Friends, crews, auctions and stickers are not exported.
- **Inventory** (account > Open inventory): the game's layout (Parts, Drift Item with the Dress-Up / Tuning / Misc.
  slots, Stickers, Auction). Drag an item onto a car slot to put it on, from the car back to take it off; a part only
  goes on the cars it fits, the car's own parts stay with it. "In use" marks what a car wears.
- **3D garage** (account > Garage): the character's cars with their parts, paint, neon, decals and plate, floor by
  floor. Selling a car shows its price and its parts' (Cash items at 1 CC = 10 Mito) and sells it with or without them.
- **More…**: auction house, GM panel (GM accounts), community, rankings, Coupon Book, licenses, production skill book,
  Gotcha and the **Drift Shop**: the shop's rows with a 3D preview on the chosen car (paint and decal colour window,
  aero kits, wings that fit the car, wheels, neon, plate text); checkout picks the days of each item; a V upgrade is
  applied when bought.
- The 3D models (garage, shop, inventory, Coupon Book, Gotcha) are read from the client's own files and drawn in the
  launcher: an approximation, which can have bugs or missing parts. Settings > Video has their quality (low / medium
  / high).
- **Server** (Settings > Server): this computer, another IP (with a test), or "Search servers on the network": a UDP
  question on port 11097 and a knock on the login ports of the local /24 list the openDC servers on the LAN. On Linux
  the server's firewall needs those ports open (e.g. `sudo ufw allow 11097/udp` and `sudo ufw allow 11105:11151/tcp`).
  **Option parts**: `[items] option_parts` (op_S / op_C / op_A / op_B / op_F on a part's slot), kept in the launcher's
  settings and written into `emulator.ini` before every server start, so an emulator update doesn't reset it.
- **Video** (Settings > Video): written straight into the client's `Data/Init/goption.ini` (resolution from 800x600
  up to the user's screen, window / fullscreen, HUD, anti-aliasing, preset and details, motion blur none / normal,
  view distance, fog, car outline). `DriftCityLauncher.ini` gets the matching `display` and `main_ui_type`.
- **Linux / Proton**: the launcher writes `[linux] runner / proton / steam` in `DriftCityLauncher.ini`. It picks the
  system's Proton first (`/usr/share/steam/compatibilitytools.d`, e.g. CachyOS's `proton-cachyos-slr`), otherwise
  the newest one found in Steam, Heroic or Lutris (native and Flatpak). With none, PLAY stays disabled and the
  Proton menu (Settings > Video > Proton…) can download a GE-Proton release or import a folder / archive. A prefix
  made by plain Wine (no `tracked_files`) is moved aside so Proton can make its own.
- **Windows**: before starting the game it marks `DriftCity.exe` and `DriftCityLauncher.exe` as high-DPI aware for
  the current user (`HKCU\...\AppCompatFlags\Layers`, `~ HIGHDPIAWARE`, other flags kept). Without it, display
  scaling of 125% / 150% blows the game window up and cuts it off at high resolutions. Settings > Advanced has
  buttons for `Emulator/tools/laa.py` (check / apply / remove) and "Restore backup"
  (`client_backup/DriftCity.exe.before_laa`).
- **Mods** (experimental, off by default): "Dealership Style Rice Enhanced" gives the openDC cars that Enhanced Rice
  also has (about 360) Rice's V, required level, prices per V, coupons and dealership order, and puts every other
  openDC car with a model in the dealership too, in its V tab, for sale. A bought car comes in the V the dealership
  shows, at that V's price (on the server, the VehicleUpgrade rows below it get Capacity 0, so `start_grade` gives it).
  The V9 and special cars only openDC has get prices in Rice's ranges from a 1-10 score of the real car
  (`app/mods/rice_shop/carros_opendc.tsv`), and the dealership is ordered by V and price, with the special cars last.
  openDC's Coupon Book stays as it is and its cars are sold at the book's V; the gotcha restriction (VehicleList
  Req Cond GOTCHA / LOTTO / EVENT) is taken off, SMALL (the MINI and small ST cars' scale) is kept
  (`app/helper/odc_mods.py`, reference tables in `app/mods/rice_shop/`). It changes the client's `Data\Init.agt` and
  the server's `server_data_2016/Init` tables together, keeps the originals in `runtime/mods/`, and is applied again
  after an openDC or client update. Turning it off puts the originals back.
- **Bots** (Mods > "Bots", optional, off by default; 2016 client): simulated drivers based on the Enhanced Rice bots.
  Turning the mod on copies its server files (`app/mods/bots/files`) into `Emulator/`, keeping the originals, adds
  the `[bots]` section to `emulator.ini` and makes the bot characters; turning it off puts the originals back. The
  gear icon has its settings. In the game the bots drive in the cities and the lobby, chat (party, general, crew),
  open and join Battle Zone rooms, sell in the auction, join crews and parties. Not tested yet in Undercity and Neo
  City.
  - Accounts > a character > **Bots**: each character can create up to 5 bots of his own (made like a character:
    name, portrait, car). A bot has 4 stats (Speed, Cornering, Focus, Rhythm; 300 points each) that grow with its
    level and unlock bonuses at 100 / 200 / 300 points and combos; its inventory, garage, trades and licenses.
  - The **bots' map** (Mapa): orders for the party's bots (follow, stay, go to a spot, change car, lobby, shops) and
    jobs: deliveries, Chase HUV, Rush, Battle Zone races (solo or team, in a room the bot may open: its section and
    rewards are shown). A job trains the stats it uses (XP).
  - **In-game tab** (Windows and Linux X11 / XWayland, also over a fullscreen game): the party's bots, what they do,
    their booster and speed, the same orders and jobs, the formation.
- **Map** tab: every player and bot on the server, city by city (server on).
- **Members** tab: a launcher connected to another computer's server (Settings > Server > another IP) asks the host
  once; the host lets the device in (or blocks it) in Members. A member sees the host's accounts, can ask for a new
  account or send an account of his own computer (a copy), and works his characters, cars, items and bots there.
  The host's launcher answers on TCP 11098 / UDP 11097 (`app/helper/odc_relay.py`, run by the server's Python, so
  only Python needs the firewall). When the host closes the server, the members get a notice and the game closes.
- Texts of the bots' windows and the in-game tab in pt / en / ru; the bots' chat lines in the game follow the
  launcher's language (Portuguese or English; English for Russian, the game's chat font).
- **Graphic quality** presets work like the game's (DriftCity.exe 0x4f4b50): speed / Normal / quality set the same keys;
  changing a detail makes it Custom.
- **Check files** (Settings > Folders): the client against `runtime/client_manifest.json` (written at install; an
  adopted folder gets its main files checked and the whole archive compared at repair), the server against the GitHub
  tree of the installed commit, and the portable Python / PostgreSQL. "Download what is missing" brings back only
  those files (never overwriting `emulator.ini` or other existing server files) with the progress on Home.
- Settings also has: local server or another IP (with a test), database backup (manual and one a day, the last 7
  kept), repair the client tables, folders, and the launcher / server / database / game logs.

## Install folder

```
<openDC folder>              default: ~/Games/openDC (Settings > Folders)
  DriftCity Dev Ed/          the 2016 client (Client US/ for 2011)
  Emulator/  Launcher/       from this repository
  runtime/
    python/  pgsql/  pgdata/ portable Python, PostgreSQL and its data
    logs/                    launcher.log, server.out, postgres.log (the 5 newest of each are kept)
    backups/  proton/  downloads/  tmp/
```

The launcher's own settings are in `%APPDATA%\openDC Launcher\config.json` (Windows) or
`~/.config/openDC Launcher/config.json` (Linux).

## Building

```sh
pip install pefile pillow      # for seticon.py (the Windows exe icon)
./build.sh                     # Linux; downloads Electron, 7-Zip and appimagetool once into .cache/
```

Out come `out/openDC-Launcher-<version>-x86_64.AppImage` and `out/openDC-Launcher-<version>-Windows.zip`. The version
is in `app/package.json`. The Windows build is made on Linux: Electron's `electron.exe` renamed, with the icon
written by `seticon.py` (no rcedit needed).

To run from source while working on it: unpack Electron 45 anywhere and run `electron app/` (the Python helper is
then taken from `app/helper/`).

## Code

| File | What |
|---|---|
| `app/main.js` | window, tray, IPC API (`window.odc`), start / stop on open / close, updates |
| `app/preload.js` | the API the page sees |
| `app/backend/core.js` | config, paths, logging, downloads (incl. Google Drive's large-file confirm), extraction, ini read / write |
| `app/backend/install.js` | install steps, GitHub commits / zip, README client links |
| `app/backend/server.js` | portable Python and PostgreSQL, database create / start / stop / backup, emulator start / stop, control port |
| `app/backend/game.js` | starting the client and watching it, Proton search / download / import, DPI flag, `laa.py` |
| `app/backend/accounts.js` | accounts and characters (helper + control port) |
| `app/backend/settings.js` | `goption.ini` |
| `app/backend/verify.js` | Settings > Folders > Check files: manifest, GitHub tree, repair |
| `app/backend/updates.js` | emulator / client / launcher update checks and installs |
| `app/helper/odc_helper.py` | database work (pg8000), JSON in / out on stdin / stdout |
| `app/helper/odc_mods.py`, `app/backend/mods.js` | mods: client + server table changes, backups |
| `app/ui/` | the page: `index.html`, `app.css`, `app.js`, `i18n.js` (pt / en / ru), `assets/` |
| `app/backend/members.js`, `app/helper/odc_relay.py` | Members: the host's answers to other launchers, the member side |
| `app/backend/overlay.js`, `app/helper/odc_overlay.py`, `app/ui/overlay.*` | the in-game bots tab and its game-window tracker |
| `app/ui/bots.js`, `botsim.js`, `mapa.js`, `members.js`, `botstatus.js` | bots window, bots' map, Map tab, Members tab, bots' status texts |
| `app/mods/bots/` | the bots mod: its server files, `[bots]` ini lines, manifest (rev) |

## Known limits

- Windows 7 and 8.1 can't run Electron 45; the server part of the launcher needs Windows 10 or newer.
- The exe is not code-signed: SmartScreen asks once ("More info" > "Run anyway").
- The client update check sees a new client only when the README link changes, not when the file behind the same
  link is replaced.
- Tested by script on Linux (install steps, database, server, accounts, export / import, video, Proton search,
  `laa.py`); played on Windows 10 and CachyOS. Not tested yet: the self-update with a real release (the first one is
  `launcher-v0.1.1`), and the launcher's DPI flag on a real high-DPI Windows screen.
- Bots (0.2.0): the game may still crash in some cases with bots around (one cause, a bot portrait the 2016 client has
  no model for, is fixed); a bot gaining a new license was not tested yet; Rush with bots and Russian chat in the
  game were not tested.
- Decals and stickers in the 3D views still need review: decals are placed by approximation (the client's own
  placement rects were not found; older cars use a side projection), so some show in the wrong place or size.
