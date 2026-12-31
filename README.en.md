<div align="center">

# K-LAN

**Party games for friends on the same Wi-Fi, played on their phones.**
A remote-style panel opens on the computer; everyone scans a QR code and joins in the browser. Nothing to install, no internet needed.

[Türkçe](README.md) · **English**

![K-LAN: the remote panel, Tombala on a phone, Trust No One](docs/images/hero.jpg)

</div>

> The games' interface is in Turkish. This page explains what everything means.

---

## Contents

- [How it works](#how-it-works)
- [Games](#games)
- [Installation](#installation)
- [Remote keys](#remote-keys)
- [Host, lobby and dropped connections](#host-lobby-and-dropped-connections)
- [Add your own questions and characters](#add-your-own-questions-and-characters)
- [Troubleshooting](#troubleshooting)
- [Adding a new game](#adding-a-new-game)
- [Project layout](#project-layout)

---

## How it works

<table>
<tr>
<td align="center" width="33%"><img src="docs/images/panel-off.png" width="210" alt="Remote panel"></td>
<td align="center" width="33%"><img src="docs/images/qr.png" width="230" alt="QR code window"></td>
<td align="center" width="33%"><img src="docs/images/bilgi-phone.jpg" width="210" alt="A game on a phone"></td>
</tr>
<tr>
<td><b>1. Pick a game</b><br>Open <code>K-LAN.exe</code> on the computer. Choose a game with the arrow keys and press <b>BAŞLAT</b> (start) in the middle.</td>
<td><b>2. Scan the QR</b><br>When the server starts, a QR code appears. Phones on the same Wi-Fi scan it with the camera.</td>
<td><b>3. Play</b><br>Everyone types a name and joins. The first player in becomes the <b>host</b> and starts the game.</td>
</tr>
</table>

- Games run in the browser: phone, tablet or computer all work.
- Everything stays on your local network. No internet connection needed.
- If a phone's screen locks or the page reloads, the player is not dropped and continues where they left off.

---

## Games

| Game | Players | Length | In short |
|---|---|---|---|
| [Tombala](#tombala) | 2+ | 15–30 min | Turkish New Year's bingo: ticket, beans, a bag of tiles |
| [Bilgi Yarışması (Quiz)](#bilgi-yarışması-quiz) | 1+ | 5–15 min | Multiple choice, faster answers score more |
| [OK mu NOK mu? (OK or not OK)](#ok-mu-nok-mu-ok-or-not-ok) | 2+ | 5–15 min | Is this acceptable? Secret vote, open result |
| [Trust No One](#trust-no-one) | 3+ | 10–20 min | Find the saboteur among you |
| [Kiss · Kill · Marry](#kiss--kill--marry) | 2+ | as long as you like | Score by picking what others pick |
| [Money Bags](#money-bags) | 2 | 5–10 min | One hides the money in a sack, the other searches |

### Tombala

![Tombala](docs/images/tombala.jpg)

Classic Turkish bingo. Everyone gets a 3-row ticket; the host draws numbered tiles from the bag
(or a tile is drawn automatically every 3 seconds). Drawn numbers are marked on your ticket with a bean.

- **1. Çinko** (first line): complete one row and press the button (10 points)
- **2. Çinko** (second line): complete two rows (20 points)
- **Tombala**: the whole ticket (50 points)

Press too early and the server checks and tells you "not yet"; points only go to someone who really completed it.

### Bilgi Yarışması (Quiz)

<img src="docs/images/bilgi.jpg" alt="Quiz" width="100%">

The question appears on every screen at the same time.

1. In the lobby, the host picks how many questions (5 / 10 / 15 / 20) and starts.
2. Each question has **20 seconds**. Everyone marks one of 4 answers; answers can't be changed.
3. When everyone has answered or time runs out, the correct answer, who picked what, and the standings are shown.
4. A correct answer is worth **500–1000 points**: the faster, the more. Wrong or blank: 0.

Questions come from `games/sorular.txt`; [you can add your own](#add-your-own-questions-and-characters).

### OK mu NOK mu? (OK or not OK)

![OK mu NOK mu](docs/images/ok-nok.jpg)

A situation appears: "Pineapple on pizza", "Walking into the house with shoes on"... Everyone secretly stamps it **OK** or **NOK** (not OK).

1. In the lobby, the host picks how many questions (5 / 10 / 15 / 20 / 30) and starts.
2. Each question has **30 seconds**. You can change your mind until voting closes; nobody sees the votes meanwhile.
3. When everyone has voted or time runs out, it shows who said what. Siding with the majority is worth **1 point**; a tie gives nothing.
4. At the end the game names the pair who agree most, the pair who agree least, and whoever went against the majority most.

Questions come from `games/ok_nok.txt`; [you can add your own](#add-your-own-questions-and-characters).

### Trust No One

![Trust No One](docs/images/trustnoone.jpg)

You're in a facility's control room. One player is secretly the **saboteur (Sabotajcı)**, the rest are **technicians (Teknisyen)**.

1. Each round brings a work order. Everyone secretly chooses **YAP** (do it) or **PAS** (skip).
2. The saboteur also has a covered **SABOTAJ** switch: one click lifts the cover, a second click sabotages.
3. If the task gets done, the repair progresses; if it's sabotaged, it goes back.
4. After each round there's a vote: eliminate a suspect or skip.

**Technicians win** if the repair reaches 100% or the saboteur is eliminated.
**The saboteur wins** if only 1 technician is left standing. Needs at least 3 players.

### Kiss · Kill · Marry

![Kiss Kill Marry](docs/images/kkm.jpg)

Each round shows 3 characters (the default list is Valorant agents). Pick one to **kiss**, one to **kill**, one to **marry**.
You score when other players make the same choice: same kiss 1, same kill 1, same marry 2 points.
Once you've made two picks, the third fills in and is sent automatically.

When the round ends, the "back page" (Arka sayfa) shows who picked what:

![KKM round results](docs/images/kkm-results.jpg)

The character list is in `games/character.txt`; replace it with any names you like.

### Money Bags

![Money Bags](docs/images/money-bags.jpg)

A two-player hide-and-seek set in the Grand Bazaar. The first two players in the room play, and roles swap each round.

1. The **hider** (Saklayan) taps one of 10 sacks to hide the money. The choice is final: the money always stays with that number. They have **1 minute**, and every other screen goes dark meanwhile.
2. In that time they can drag the sacks anywhere, and shuffle where the numbers are with the **Sayıları karıştır** button. If they finish early they press **Hazırım** (ready). If time runs out before they pick, the money goes into a random sack.
3. The **seeker**'s (Arayan) screen lights up and they tap sacks to look for the money; empty sacks are removed. Only the hider sees where it is until the round ends.

If the seeker finds it they get **10 akçe**; if only one sack is left without finding it, the hider gets **5 akçe**.

---

## Installation

### Windows: ready-made .exe (recommended)

No Python needed.

1. Download `K-LAN.exe` from [Releases](https://github.com/Tamerefe/K-LAN/releases/latest) and double-click it.
2. If Windows Firewall asks, allow **Private networks** (needed for phones to connect).

You can also build it yourself by double-clicking `build.bat` in the project folder (`dist\K-LAN.exe`).
Details (Turkish): [build-tools/BUILD_INSTRUCTIONS.md](build-tools/BUILD_INSTRUCTIONS.md)

### With Python (Windows, macOS, Linux)

Needs Python 3.8 or newer. The only dependency is `aiohttp`.

```powershell
pip install -r requirements.txt
```

```powershell
python main.py
```

On Windows you can also double-click `K-LAN.bat`. If `aiohttp` is missing, the remote tells you and offers to install it with one click.

You can also run a game directly without the remote. Use `--port` to pick a port (default 8080):

```powershell
python games/tombala_game.py --port 9000
```

---

## Remote keys

<table>
<tr>
<td width="230"><img src="docs/images/panel.png" width="220" alt="Remote while a game is running"></td>
<td>

| Key | What it does |
|---|---|
| **◀ ▶ ▲ ▼** | Choose a game (keyboard arrow keys work too) |
| **BAŞLAT / DURDUR** | Start or stop the selected game's server (Enter on the keyboard) |
| **Power** (top right) | Start or stop the server |
| **QR KOD** | Show the join QR code again |
| **TARAYICI** | Open the game in this computer's browser |
| **PORT** | Change the port (while the server is stopped) |
| **KOPYALA** | Copy the join address to the clipboard |
| **YENİLE** | Rescan the `games/` folder |
| **ÇIKIŞ** | Stop the server and close the remote |

The screen shows whether it's live (YAYINDA), the port, the selected game and the address phones should open.
If the server stops unexpectedly, the screen says so.

</td>
</tr>
</table>

---

## Host, lobby and dropped connections

**Host**

- The first player to join becomes the host; the box in the corner shows who it is.
- Only the host can start the game, start a new round, and draw tiles in Tombala. Those buttons are hidden for everyone else, and the server only accepts them from the host.
- If the host leaves, the next player becomes host. The host can also hand over the role from the list in the corner.

**If a connection drops**

- If a phone's screen locks, the browser goes to the background, or the page reloads, the player keeps their seat for **60 seconds**.
- When the page reaches the server again, it rejoins as the same player: score, Tombala ticket, Trust No One role, and the sack they hid money in are all kept.
- If the host drops, the role passes to the next player for the moment and comes back when they return.
- A player who doesn't return within 60 seconds is removed. Change the time with the `KLAN_RECONNECT_GRACE` environment variable (seconds).
- Sessions are per tab: open two tabs on one computer to be two separate players.

---

## Add your own questions and characters

**Quiz**: write one question per line in `games/sorular.txt`. The first answer is the correct one; the game shuffles the options. 2–4 answers per question.

```
What is the capital of Turkey? | Ankara | Istanbul | Izmir | Bursa
```

The file is read again for every new quiz, so there's no need to restart the server. Broken lines are skipped with a warning in the server console.

**OK mu NOK mu?**: write one situation per line in `games/ok_nok.txt`. Ones with no right answer, that start an argument, work best. This file is also read again for every new game.

**Kiss · Kill · Marry**: write one name per line in `games/character.txt`.

---

## Troubleshooting

**The phone can't open the page**

1. The phone and computer must be on the **same Wi-Fi**. Guest networks and the router's "AP/client isolation" setting stop devices from seeing each other.
2. Allow **Private networks** in Windows Firewall. If your network is marked "Public", phones can't connect.
3. Try typing the address instead of scanning (it's on the remote's screen, e.g. `192.168.1.20:8080`).

**"Port in use" error**
Another program, or an old server left running, is using the same port. Use the **PORT** key on the remote to pick another number (e.g. 8081) and start again.

**`No module named 'aiohttp'`**
If you run from Python, run `pip install -r requirements.txt`. If an `.exe` you built yourself shows this, run `build.bat` again with a Python that has `aiohttp` installed; the build script now checks for it.

---

## Adding a new game

Put a file ending in `*_game.py` in the `games/` folder and the remote lists it automatically.
The game's name is read from the page's `<title>` tag.

<details>
<summary>Example template</summary>

```python
# games/new_game_game.py
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from lan.lan_server import create_app, run_server
import lan.lan_server as lan_module

async def handle_game_message(ws, data):
    if data.get("type") == "start_game":
        ...  # start the game

async def on_player_joined(ws, pid):
    # A player who joined or CAME BACK after a dropped connection: their page may have reloaded,
    # so send their private info (ticket, role...) to this connection again
    ...

lan_module.handle_game_message = handle_game_message
lan_module.on_player_joined = on_player_joined
# Messages only the host may send (the server rejects them from others)
lan_module.HOST_ONLY_MESSAGES = {"start_game"}

# Game HTML:
#  - add data-host-only to host buttons, data-guest-only to text only guests should see
#  - add data-klan-name to the name box and data-klan-join to the join button: after a reload
#    the shared layer presses it with the saved name and the player returns as the same person
INDEX_HTML = """<!doctype html>
<html><head><title>New Game</title></head><body>
  <input id="name" data-klan-name> <button data-klan-join onclick="...">Join</button>
  <button data-host-only onclick="...">Start game</button>
  <p data-guest-only>The host will start the game</p>
</body></html>
"""

def main():
    app = create_app(INDEX_HTML)  # the shared lobby layer is added to the page automatically
    run_server(app)               # port: --port N, otherwise 8080

if __name__ == "__main__":
    main()
```

More (Turkish): [games/README.md](games/README.md) and [lan/README.md](lan/README.md)

</details>

---

## Project layout

<details>
<summary>Folders and files</summary>

```
K-LAN/
├── main.py                    # Remote panel (game picker)
├── K-LAN.bat                  # Quick start with Python
├── build.bat                  # Build the .exe
├── requirements.txt           # Dependency: aiohttp
├── docs/images/               # README images
├── build-tools/               # .exe build tools
├── games/
│   ├── tombala_game.py
│   ├── bilgi_yarismasi_game.py
│   ├── ok_nok_game.py
│   ├── trustnoone_game.py
│   ├── kkm_game.py
│   ├── money_bags_game.py
│   ├── sorular.txt            # Quiz questions
│   ├── ok_nok.txt             # OK mu NOK mu? questions
│   └── character.txt          # KKM characters
└── lan/
    ├── lan_server.py          # WebSocket server, lobby, host, reconnect
    └── qr.py                  # Dependency-free QR code generator
```

</details>

---

## Contributing

Pull requests with new game ideas and fixes are welcome.

## License

MIT. See [LICENSE](LICENSE) for details.
