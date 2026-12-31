# ok_nok_game.py
# OK mu NOK mu? - LAN Edition
#
# Ekrana bir durum gelir ("Çorapla uyumak"), herkes gizlice OK ya da NOK damgasını basar.
# Oylama kapanınca kimin ne dediği açılır; çoğunlukla aynı fikirde olan puan alır.
# Durumlar games/ok_nok.txt dosyasından gelir.

import asyncio
import os
import random
import sys
from itertools import combinations

# LAN server modülünü ekle
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from lan.lan_server import (
    create_app, run_server, broadcast, build_payload,
    players, player_by_ws, host_id, is_online
)
import lan.lan_server as lan_module

# --- Oyun Ayarları ---
VOTE_TIME = 30                     # saniye: her durum için oylama süresi
MIN_PLAYERS = 2
ITEMS_PER_GAME = 10                # lobide varsayılan soru sayısı
COUNT_CHOICES = (5, 10, 15, 20, 30)
MIN_SHARED_VOTES = 3               # "en uyumlu ikili" için birlikte oylanan en az soru

ITEMS_FILE = os.path.join(os.path.dirname(__file__), "ok_nok.txt")

DEFAULT_ITEMS = [  # ok_nok.txt yoksa ya da boşsa
    "Pizzaya ananas koymak",
    "Ayakkabıyla eve girmek",
    "Mesajı görüp ertesi gün cevap vermek",
    "Son dilimi sormadan yemek",
    "Çorapla uyumak",
]

def load_items(path=ITEMS_FILE):
    """ok_nok.txt'yi oku: her satır bir durum, tekrarlar bir kez alınır"""
    items = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    items.append(line)
    return list(dict.fromkeys(items)) or list(DEFAULT_ITEMS)

# --- Oyun Durumu ---
game = {
    "phase": "lobby",          # lobby | vote | reveal | finished
    "game_id": 0,              # her başlat/sıfırla'da artar; eski zamanlayıcıları durdurur
    "items": [],               # bu oyunun durumları
    "index": -1,
    "votes": {},               # pid -> True (OK) / False (NOK)
    "history": [],             # kapanan oylamalar: [{pid: bool}, ...]
    "started_at": 0.0,
    "scores": {},              # pid -> çoğunlukla aynı fikirde olduğu soru sayısı
    "count": ITEMS_PER_GAME,
    "available": len(load_items()),
}

def now():
    return asyncio.get_running_loop().time()

def online_players():
    return [pid for pid in players if is_online(pid)]

def count_options():
    """Host'un seçebileceği soru sayıları (elde olandan fazlası olmasın)"""
    return [n for n in COUNT_CHOICES if n <= game["available"]] or [game["available"]]

def majority(votes):
    """True: OK çoğunlukta, False: NOK çoğunlukta, None: berabere ya da oy yok"""
    ok = sum(votes.values())
    nok = len(votes) - ok
    return None if ok == nok else ok > nok

def final_report():
    """Oyun sonu tutanağı: en uyumlu ve en zıt ikili, çoğunluğa en çok ters düşen"""
    history = game["history"]
    report = {}
    pairs = []
    for a, b in combinations(players, 2):
        shared = [v for v in history if a in v and b in v]
        if len(shared) >= MIN_SHARED_VOTES:
            same = sum(v[a] == v[b] for v in shared)
            pairs.append((round(100 * same / len(shared)), [players[a]["name"], players[b]["name"]]))
    if pairs and len(players) > 2:   # iki kişide tek ikili var: en uyumlu da en zıt da o olurdu
        best, worst = max(pairs, key=lambda p: p[0]), min(pairs, key=lambda p: p[0])
        if best[0] > worst[0]:
            report["closest"] = {"names": best[1], "percent": best[0]}
            report["opposite"] = {"names": worst[1], "percent": worst[0]}
    elif pairs:
        report["pair"] = {"names": pairs[0][1], "percent": pairs[0][0]}
    against = {pid: sum(pid in v and majority(v) not in (None, v[pid]) for v in history) for pid in players}
    top = max(against.values(), default=0)
    if top:
        report["rebel"] = {"names": [players[p]["name"] for p, n in against.items() if n == top], "count": top}
    return report

async def send_state():
    """Ortak durum. Oylama sürerken kimin ne dediği ve oy dağılımı gönderilmez."""
    phase = game["phase"]
    state = {
        "players": [{"id": pid, "name": p["name"], "score": game["scores"].get(pid, 0),
                     "online": is_online(pid),
                     "voted": phase == "vote" and pid in game["votes"]}
                    for pid, p in players.items()],
        "host_id": host_id(),
        "phase": phase,
        "game_id": game["game_id"],
        "index": game["index"],
        "total": len(game["items"]),
        "count": game["count"],
        "count_options": count_options(),
        "min_players": MIN_PLAYERS,
        "duration": VOTE_TIME,
    }
    if phase in ("vote", "reveal"):
        state["item"] = game["items"][game["index"]]
    if phase == "vote":
        state["time_left"] = round(max(0.0, game["started_at"] + VOTE_TIME - now()), 2)
    elif phase == "reveal":
        state["votes"] = {pid: v for pid, v in game["votes"].items() if pid in players}
        state["majority"] = majority(game["votes"])
        state["last"] = game["index"] >= len(game["items"]) - 1
    elif phase == "finished":
        state["report"] = final_report()
    await broadcast(build_payload("state", **state))

async def start_game(ws, count):
    if len(online_players()) < MIN_PLAYERS:
        await ws.send_str(build_payload("error", msg=f"Başlamak için en az {MIN_PLAYERS} oyuncu gerekli"))
        return
    pool = load_items()
    game["available"] = len(pool)
    if count in count_options():
        game["count"] = count
    game["count"] = min(game["count"], len(pool))
    game["game_id"] += 1
    game["items"] = random.sample(pool, game["count"])
    game["history"] = []
    game["scores"] = {}
    await ask(0)

async def ask(index):
    game["phase"] = "vote"
    game["index"] = index
    game["votes"] = {}
    game["started_at"] = now()
    asyncio.ensure_future(vote_timer(game["game_id"], index))
    await send_state()

async def vote_timer(game_id, index):
    await asyncio.sleep(VOTE_TIME)
    if game["game_id"] == game_id and game["index"] == index:
        await reveal()

async def reveal():
    """Süre doldu ya da herkes oy verdi: çoğunlukla aynı fikirde olanlara 1 puan"""
    if game["phase"] != "vote":
        return
    game["phase"] = "reveal"
    votes = game["votes"]
    game["history"].append(votes)
    winner = majority(votes)
    for pid, vote in votes.items():
        if vote == winner:
            game["scores"][pid] = game["scores"].get(pid, 0) + 1
    await send_state()

async def reveal_if_everyone_voted():
    expected = online_players()
    if game["phase"] == "vote" and expected and all(pid in game["votes"] for pid in expected):
        await reveal()

async def handle_vote(ws, pid, data):
    """Oylama kapanana kadar fikir değiştirilebilir"""
    ok = data.get("ok")
    if game["phase"] != "vote" or not isinstance(ok, bool):
        return
    if data.get("index") != game["index"]:
        return  # önceki sorudan geciken dokunuş yeni soruya oy sayılmasın
    game["votes"][pid] = ok
    await send_state()
    await reveal_if_everyone_voted()

async def next_item():
    if game["phase"] != "reveal":
        return
    if game["index"] + 1 < len(game["items"]):
        await ask(game["index"] + 1)
    else:
        game["phase"] = "finished"
        await send_state()

async def reset_game():
    game["game_id"] += 1
    game["phase"] = "lobby"
    game["items"] = []
    game["index"] = -1
    game["votes"] = {}
    game["history"] = []
    game["scores"] = {}
    game["available"] = len(load_items())
    await send_state()

async def handle_game_message(ws, data):
    pid = player_by_ws.get(ws)
    if not pid:
        return
    typ = data.get("type")
    payload = data.get("data")
    if not isinstance(payload, dict):
        payload = {}
    if typ == "vote":
        await handle_vote(ws, pid, payload)
    elif typ == "start_game":
        if game["phase"] in ("lobby", "finished"):
            await start_game(ws, payload.get("count"))
    elif typ == "next_item":
        await next_item()
    elif typ == "reset_game":
        await reset_game()

async def on_player_joined(ws, pid):
    """Sayfası yenilenen oyuncu bu soruda ne oy verdiğini bilmez"""
    if game["phase"] == "vote" and pid in game["votes"]:
        await ws.send_str(build_payload("your_vote", index=game["index"], ok=game["votes"][pid]))

async def on_player_left(pid):
    game["votes"].pop(pid, None)
    await reveal_if_everyone_voted()

lan_module.handle_game_message = handle_game_message
lan_module.send_state = send_state
lan_module.on_player_joined = on_player_joined
lan_module.on_player_left = on_player_left
lan_module.HOST_ONLY_MESSAGES = {"start_game", "next_item", "reset_game"}

# --- HTML ---
INDEX_HTML = r"""<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<title>OK mu NOK mu?</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
/* Kalite kontrol masası: yeşil kesim matı, karton muayene etiketi, ahşap saplı damgalar */
:root {
  --mat: #17594d;
  --mat-line: rgba(196, 232, 214, .13);
  --mat-ink: #c6e6d6;
  --card: #e9cf9a;
  --card-dark: #c9a765;
  --label: #fbf6e9;
  --ink: #2b2417;
  --ink-soft: #6d5c3d;
  --ok: #14713c;
  --nok: #c2271c;
  --wood: #a86a36;
  --wood-dark: #6f4320;
  --slab: Rockwell, "Rockwell Nova", "Roboto Slab", "Sitka Heading", Georgia, serif;
  --sans: "Trebuchet MS", "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body {
  margin: 0; min-height: 100vh; padding: 18px 16px 120px;
  font: 16px/1.4 var(--sans); color: var(--mat-ink);
  background-color: var(--mat);
  background-image:
    linear-gradient(var(--mat-line) 2px, transparent 2px),
    linear-gradient(90deg, var(--mat-line) 2px, transparent 2px),
    linear-gradient(var(--mat-line) 1px, transparent 1px),
    linear-gradient(90deg, var(--mat-line) 1px, transparent 1px);
  background-size: 100px 100px, 100px 100px, 20px 20px, 20px 20px;
}
main { max-width: 680px; margin: 0 auto; }
button { font-family: inherit; cursor: pointer; }
button:focus-visible, input:focus-visible, select:focus-visible { outline: 3px solid #ffd84d; outline-offset: 3px; }

.top { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 30px; }
.top h1 { margin: 0; font: 700 25px/1 var(--slab); color: var(--label); }
.top h1 i { font-style: normal; padding: 1px 7px 2px; border-radius: 4px; color: #fff; }
.top h1 i.o { background: #1d8a4b; }
.top h1 i.n { background: var(--nok); }
.meta { display: flex; align-items: center; gap: 14px; font-size: 14px; white-space: nowrap; }
.meta b { color: var(--label); font-variant-numeric: tabular-nums; }
.link { background: none; border: 0; padding: 4px 0; color: var(--mat-ink); font-size: 14px; text-decoration: underline; text-underline-offset: 3px; }

/* Muayene etiketi: köşeleri kesik karton, delik ve ip */
.tag-wrap { position: relative; filter: drop-shadow(0 8px 10px rgba(0,0,0,.35)); }
.tag-wrap::before { /* ip */
  content: ""; position: absolute; left: 50%; top: -20px; width: 2px; height: 44px; background: #efe6cf; transform: rotate(9deg); transform-origin: bottom; z-index: 1;
}
.tag {
  position: relative; color: var(--ink); padding: 48px 26px 24px;
  background: linear-gradient(170deg, #f0d9a8, var(--card) 60%, #dfc288);
  clip-path: polygon(34px 0, calc(100% - 34px) 0, 100% 34px, 100% 100%, 0 100%, 0 34px);
}
.tag::before { /* takviyeli delik */
  content: ""; position: absolute; left: 50%; top: 11px; width: 24px; height: 24px; margin-left: -12px;
  border-radius: 50%; background: var(--mat); border: 6px solid #b5552d;
}
.tag h2 { margin: 0 0 6px; font: 700 27px/1.15 var(--slab); }
.tag p { margin: 0 0 14px; }
.soft { color: var(--ink-soft); }

.field { display: flex; gap: 10px; margin-top: 16px; }
.field input, .field select {
  flex: 1; min-width: 0; font: 18px var(--sans); padding: 11px 12px; color: var(--ink);
  background: var(--label); border: 2px solid var(--ink); border-radius: 3px;
}
.act {
  font: 700 17px var(--sans); padding: 12px 20px; color: var(--label); background: var(--ink);
  border: 0; border-radius: 3px; white-space: nowrap;
}
.act:active { transform: translateY(1px); }
.act:disabled { background: #a08d66; color: var(--card); cursor: default; }
.act.wide { display: block; width: 100%; margin-top: 18px; padding: 15px; }

/* isimler: masadaki küçük bant etiketler */
.names { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 8px; }
.names li {
  background: var(--label); color: var(--ink); padding: 5px 11px; font-weight: 700; font-size: 15px;
  border-left: 5px solid var(--card-dark); overflow-wrap: anywhere;
}
.names li small { font-weight: 400; color: var(--ink-soft); margin-left: 5px; }
.names li.me { box-shadow: 0 0 0 2px #ffd84d; }
.names li.away { opacity: .5; }
.names li.done { border-left-color: var(--ink); }

/* soru */
.item { min-height: 96px; display: flex; align-items: center; justify-content: center; text-align: center; margin: 42px 0 14px; } /* üstte damga izine yer */
.item span { font: 700 33px/1.2 var(--slab); overflow-wrap: anywhere; text-wrap: balance; }
.clock { display: flex; align-items: center; gap: 10px; font-weight: 700; font-variant-numeric: tabular-nums; }
.clock b { min-width: 26px; text-align: right; }
.clock.low b { color: var(--nok); }
.clock div { flex: 1; height: 8px; background: rgba(43,36,23,.18); }
.clock div i { display: block; height: 100%; background: var(--ink); }
.clock.low div i { background: var(--nok); }

/* damganın etikette bıraktığı iz */
.print {
  position: absolute; right: 20px; top: 40px; padding: 3px 13px 5px; z-index: 2; pointer-events: none;
  font: 700 36px/1 var(--slab); border: 5px double currentColor; border-radius: 6px;
  transform: rotate(11deg); opacity: .82; mix-blend-mode: multiply;
}
.print.ok { color: var(--ok); }
.print.nok { color: var(--nok); }
.print.hit { animation: hit .22s ease-in; }
@keyframes hit { from { transform: rotate(4deg) scale(1.9); opacity: 0; } }

/* iki damga: ahşap blok, üstünde kâğıt etiketi */
.stamps { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin: 24px 0 18px; }
.stamp {
  position: relative; border: 0; padding: 12px; border-radius: 9px;
  background: repeating-linear-gradient(93deg, rgba(60,30,8,.13) 0 2px, transparent 2px 9px), var(--wood);
  box-shadow: 0 9px 0 var(--wood-dark), 0 15px 16px rgba(0,0,0,.35);
  transition: transform .08s, box-shadow .08s;
}
.stamp span {
  display: block; padding: 24px 4px 26px; background: var(--label); border-radius: 4px;
  font: 700 50px/1 var(--slab);
}
.stamp.ok span { color: var(--ok); }
.stamp.nok span { color: var(--nok); }
.stamp:active, .stamp.on { transform: translateY(7px); box-shadow: 0 2px 0 var(--wood-dark), 0 4px 6px rgba(0,0,0,.35); }
.stamp.on.ok span { background: var(--ok); color: #fff; }
.stamp.on.nok span { background: var(--nok); color: #fff; }
.hint { min-height: 22px; margin: 0 0 12px; text-align: center; }

/* sonuç */
.verdict { text-align: center; margin: 0; font-size: 17px; }
.verdict b { display: block; font: 700 21px var(--slab); }
.split { display: flex; height: 44px; margin: 22px 0 16px; color: #fff; font: 700 20px/44px var(--slab); overflow: hidden; border-radius: 3px; }
.split div { padding: 0 12px; min-width: 0; transition: flex-grow .5s ease-out; white-space: nowrap; }
.split .o { background: #1d8a4b; }
.split .n { background: var(--nok); text-align: right; }
.sides { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.sides h3, .on-mat { margin: 0 0 9px; font: 700 16px var(--sans); color: var(--label); }
.sides section:first-child li { border-left-color: #1d8a4b; }
.sides section:last-child li { border-left-color: var(--nok); }
.none { margin: 0; font-size: 15px; }
.below { margin-top: 22px; }
.on-mat-act { background: var(--label); color: var(--ink); }

/* tutanak */
.report { margin: 16px 0 0; padding: 0; list-style: none; border-top: 2px solid var(--ink); }
.report li { padding: 10px 0; border-bottom: 1px solid rgba(43,36,23,.3); overflow-wrap: anywhere; }
.report b { display: block; font: 700 19px/1.3 var(--slab); }
table { width: 100%; border-collapse: collapse; margin-top: 8px; }
td { padding: 8px 0; border-bottom: 1px solid rgba(43,36,23,.3); font-size: 17px; overflow-wrap: anywhere; }
td:last-child { text-align: right; white-space: nowrap; font-weight: 700; font-variant-numeric: tabular-nums; padding-left: 12px; }
tr.me td:first-child { text-decoration: underline; text-decoration-thickness: 3px; text-underline-offset: 4px; }

/* ortak lobi katmanı */
#klan-lobby { background: var(--label); color: var(--ink); border: 0; border-left: 6px solid var(--card-dark); border-radius: 0; font-family: var(--sans); }
#klan-lobby small { color: var(--ink-soft); opacity: 1; }
#klan-lobby select { background: #fff; color: var(--ink); border: 1px solid var(--ink); border-radius: 0; }
#klan-lobby .klan-icon, #klan-toast .klan-icon { display: none; }
#klan-toast { border-radius: 3px; background: var(--nok); font-family: var(--sans); }
#klan-toast.klan-ok { background: #1d8a4b; }
#klan-toast.klan-wait { background: var(--ink); }

@media (max-width: 480px) {
  .top h1 { font-size: 20px; }
  .tag { padding-left: 18px; padding-right: 18px; }
  .item span { font-size: 27px; }
  .stamp span { font-size: 42px; }
  .print { font-size: 28px; right: 12px; top: 38px; }
}
@media (prefers-reduced-motion: reduce) { .print.hit { animation: none; } .split div, .stamp { transition: none; } }
</style>
</head>
<body>
<main>
  <header class="top">
    <h1><i class="o">OK</i> mu <i class="n">NOK</i> mu?</h1>
    <div class="meta" id="meta" hidden>
      <span>Soru <b id="progress"></b></span>
      <button class="link" id="endBtn" data-host-only>Bitir</button>
    </div>
  </header>

  <section id="join" class="tag-wrap"><div class="tag">
    <h2>Olur mu, olmaz mı?</h2>
    <p>Bir durum gelir, herkes gizlice damgasını basar. Sonra kimin ne dediği ortaya çıkar.</p>
    <div class="field">
      <input id="playerName" data-klan-name placeholder="Adın" aria-label="Adın" maxlength="24" autocomplete="off">
      <button class="act" id="joinBtn" data-klan-join>Katıl</button>
    </div>
  </div></section>

  <section id="lobby" hidden>
    <div class="tag-wrap"><div class="tag">
      <h2>Ekip toplanıyor</h2>
      <p>Çoğunlukla aynı fikirde olan her soruda 1 puan alır. Berabere kalırsa kimse almaz.</p>
      <div class="field" data-host-only>
        <select id="countSel" aria-label="Soru sayısı"></select>
        <button class="act" id="startBtn">Başlat</button>
      </div>
      <p class="soft" id="lobbyHint" style="margin:12px 0 0"></p>
    </div></div>
    <div class="below"><h3 class="on-mat">Masadakiler</h3><ul class="names" id="lobbyNames"></ul></div>
  </section>

  <section id="round" hidden>
    <div class="tag-wrap">
      <div class="print" id="print" hidden></div>
      <div class="tag">
        <div class="item"><span id="itemText"></span></div>
        <div class="clock" id="clock"><div><i id="clockBar"></i></div><b id="clockText"></b></div>
        <p class="verdict" id="verdict"></p>
      </div>
    </div>
    <div id="voteBox">
      <div class="stamps">
        <button class="stamp ok" id="okBtn" aria-pressed="false"><span>OK</span></button>
        <button class="stamp nok" id="nokBtn" aria-pressed="false"><span>NOK</span></button>
      </div>
      <p class="hint" id="hint" role="status"></p>
      <ul class="names" id="voteNames"></ul>
    </div>
    <div id="revealBox" hidden>
      <div class="split"><div class="o" id="splitOk"></div><div class="n" id="splitNok"></div></div>
      <div class="sides">
        <section><h3>OK diyenler</h3><ul class="names" id="okNames"></ul></section>
        <section><h3>NOK diyenler</h3><ul class="names" id="nokNames"></ul></section>
      </div>
      <p class="hint below" id="absent"></p>
      <button class="act wide on-mat-act" id="nextBtn" data-host-only></button>
      <p class="hint" data-guest-only>Host sıradaki soruya geçecek.</p>
    </div>
  </section>

  <section id="final" class="tag-wrap" hidden><div class="tag">
    <h2>Muayene tutanağı</h2>
    <p class="soft">Puan, çoğunlukla aynı fikirde olunan soru sayısı.</p>
    <table><tbody id="board"></tbody></table>
    <ul class="report" id="report"></ul>
    <button class="act wide" id="againBtn" data-host-only>Yeni oyun</button>
  </div></section>
</main>

<script>
const $ = (id) => document.getElementById(id);
let ws, me = null, st = null, roundKey = '', myVote = null, deadline = 0;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function send(type, data) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type, data }));
}

function connect() {
  ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws');
  ws.onmessage = (e) => { let m; try { m = JSON.parse(e.data); } catch (_) { return; } onMessage(m); };
}

function onMessage(m) {
  if (m.type === 'joined') {
    me = m.pid;
    render();
  } else if (m.type === 'state') {
    const key = m.game_id + ':' + m.index;
    if (key !== roundKey) { roundKey = key; myVote = null; }
    if (!st || st.phase !== m.phase) scrollTo(0, 0);   // yeni ekran baştan görünsün
    st = m;
    if (m.phase === 'vote') deadline = performance.now() + m.time_left * 1000;
    render();
  } else if (m.type === 'your_vote') {
    if (st && m.index === st.index) { myVote = m.ok; render(); }
  } else if (m.type === 'error') {
    $('lobbyHint').textContent = m.msg;
  }
}

function fillNames(list, people, note) {
  list.textContent = '';
  people.forEach((p) => {
    const li = el('li', [p.id === me && 'me', !p.online && 'away', p.voted && 'done'].filter(Boolean).join(' '), p.name);
    const extra = !p.online ? 'bağlantı koptu' : note ? note(p) : '';
    if (extra) li.appendChild(el('small', '', extra));
    list.appendChild(li);
  });
}

function render() {
  if (!st || !me) return;
  const phase = st.phase, inRound = phase === 'vote' || phase === 'reveal';
  $('join').hidden = true;
  $('lobby').hidden = phase !== 'lobby';
  $('round').hidden = !inRound;
  $('final').hidden = phase !== 'finished';
  $('meta').hidden = !inRound;
  if (phase === 'lobby') renderLobby();
  else if (inRound) renderRound();
  else renderFinal();
}

function renderLobby() {
  fillNames($('lobbyNames'), st.players, (p) => p.id === st.host_id ? 'host' : '');
  const sel = $('countSel'), wanted = st.count_options.join();
  if (sel.dataset.opts !== wanted) {
    sel.textContent = '';
    st.count_options.forEach((n) => { const o = el('option', '', n + ' soru'); o.value = n; sel.appendChild(o); });
    sel.dataset.opts = wanted;
    sel.value = st.count;
  }
  const missing = st.players.filter((p) => p.online).length < st.min_players;
  $('startBtn').disabled = missing;
  $('lobbyHint').textContent = missing ? 'En az ' + st.min_players + ' kişi gerekli.'
    : st.host_id === me ? 'Herkes geldiyse başlat.' : 'Oyunu host başlatacak.';
}

function renderRound() {
  const reveal = st.phase === 'reveal';
  $('progress').textContent = (st.index + 1) + '/' + st.total;
  $('itemText').textContent = st.item;
  $('voteBox').hidden = reveal;
  $('revealBox').hidden = !reveal;
  $('clock').hidden = reveal;
  $('verdict').hidden = !reveal;
  showPrint(reveal ? st.votes[me] : myVote);
  for (const [id, value] of [['okBtn', true], ['nokBtn', false]]) {
    $(id).classList.toggle('on', myVote === value);
    $(id).setAttribute('aria-pressed', String(myVote === value));
  }
  if (reveal) return renderReveal();
  const waiting = st.players.filter((p) => p.online && !p.voted).length;
  $('hint').textContent = myVote === null || myVote === undefined ? 'Sence?'
    : waiting ? waiting + ' kişi bekleniyor. Fikrini hâlâ değiştirebilirsin.' : '';
  fillNames($('voteNames'), st.players, (p) => p.voted ? 'damgaladı' : 'düşünüyor');
  tick();
}

function showPrint(vote) {
  const p = $('print'), has = vote === true || vote === false;
  const cls = 'print ' + (vote ? 'ok' : 'nok');
  p.hidden = !has;
  if (!has) { p.className = 'print'; return; }
  if (p.classList.contains(vote ? 'ok' : 'nok')) return;   // iz zaten duruyor: yeniden basma
  p.textContent = vote ? 'OK' : 'NOK';
  p.className = cls;
  void p.offsetWidth;                                      // animasyonu baştan başlat
  p.classList.add('hit');
}

function renderReveal() {
  const voters = st.players.filter((p) => p.id in st.votes);
  const ok = voters.filter((p) => st.votes[p.id]), nok = voters.filter((p) => !st.votes[p.id]);
  const v = $('verdict');
  v.textContent = '';
  if (!voters.length) v.textContent = 'Kimse damga basmadı.';
  else if (st.majority === null) v.append(el('b', '', 'Berabere.'), ' Bu soruda puan yok.');
  else {
    v.append(el('b', '', (ok.length && nok.length ? 'Çoğunluk: ' : 'Oybirliği: ') + (st.majority ? 'OK' : 'NOK')));
    if (me in st.votes) v.append(st.votes[me] === st.majority ? ' Sen de aynı fikirdesin, +1.' : ' Sen farklı düşünüyorsun.');
  }
  const bars = [['splitOk', ok.length, 'OK'], ['splitNok', nok.length, 'NOK']];
  $('splitOk').parentNode.hidden = !voters.length;
  bars.forEach(([id, n, name]) => {
    $(id).style.flex = n + ' 1 0';
    $(id).style.display = n ? '' : 'none';
    $(id).textContent = '%' + Math.round(100 * n / (voters.length || 1));
  });
  fillNames($('okNames'), ok);
  fillNames($('nokNames'), nok);
  for (const [list, people] of [['okNames', ok], ['nokNames', nok]]) {
    if (!people.length) $(list).appendChild(el('p', 'none', 'Kimse'));
  }
  const absent = st.players.filter((p) => !(p.id in st.votes)).map((p) => p.name);
  $('absent').hidden = !absent.length;
  $('absent').textContent = 'Oy vermedi: ' + absent.join(', ');
  $('nextBtn').textContent = st.last ? 'Sonuçları göster' : 'Sıradaki soru';
}

function renderFinal() {
  const body = $('board');
  body.textContent = '';
  st.players.slice().sort((a, b) => b.score - a.score || a.name.localeCompare(b.name, 'tr')).forEach((p) => {
    const tr = el('tr', p.id === me ? 'me' : '');
    tr.append(el('td', '', p.name), el('td', '', p.score + '/' + st.total));
    body.appendChild(tr);
  });
  const r = st.report, ul = $('report');
  ul.textContent = '';
  const line = (label, names, note) => {
    const li = el('li', '', label);
    li.appendChild(el('b', '', names.join(' ve ')));
    li.appendChild(el('span', 'soft', note));
    ul.appendChild(li);
  };
  if (r.pair) line('Uyumunuz', r.pair.names, 'Aynı damga: %' + r.pair.percent);
  if (r.closest) line('En uyumlu ikili', r.closest.names, 'Aynı damga: %' + r.closest.percent);
  if (r.opposite) line('En zıt ikili', r.opposite.names, 'Aynı damga: %' + r.opposite.percent);
  if (r.rebel) line('Çoğunluğa en çok ters düşen', r.rebel.names, r.rebel.count + ' soruda farklı düşündü');
  ul.hidden = !ul.children.length;
}

function tick() {
  if (!st || st.phase !== 'vote') return;
  const left = Math.max(0, deadline - performance.now()) / 1000;
  $('clockBar').style.width = (100 * left / st.duration) + '%';
  $('clockText').textContent = Math.ceil(left);
  $('clock').classList.toggle('low', left <= 5);
}

function vote(ok) {
  if (!st || st.phase !== 'vote') return;
  myVote = ok;                 // anında göster
  send('vote', { ok, index: st.index });
  renderRound();
}

$('joinBtn').onclick = () => {
  const name = $('playerName').value.trim();
  if (!name) { $('playerName').focus(); return; }
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'join', name }));
};
$('playerName').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('joinBtn').click(); });
$('okBtn').onclick = () => vote(true);
$('nokBtn').onclick = () => vote(false);
$('startBtn').onclick = () => send('start_game', { count: parseInt($('countSel').value, 10) });
$('nextBtn').onclick = () => send('next_item');
$('againBtn').onclick = () => send('reset_game');
$('endBtn').onclick = () => { if (confirm('Oyun bitirilip lobiye dönülsün mü?')) send('reset_game'); };
setInterval(tick, 200);
connect();
</script>
</body>
</html>
"""

def main():
    print("OK mu NOK mu? - LAN Edition")
    print(f"{len(load_items())} soru yüklendi ({os.path.basename(ITEMS_FILE)})")
    print("=" * 50)
    app = create_app(INDEX_HTML)
    run_server(app)

if __name__ == "__main__":
    main()
