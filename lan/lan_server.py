# lan_server.py
# LAN sunucusu - WebSocket üzerinden çok oyunculu oyunlar için

import asyncio
import json
import os
import secrets
import sys
import traceback
from aiohttp import web, WSMsgType

# Çıktı UTF-8 olmayan bir konsola/dosyaya yönlenirse emoji'li print'ler
# oyunu çökertmesin
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass

HOST = "0.0.0.0"
PORT = 8080

# --- Hafıza durumu ---
clients = set()                # WebSocket bağlantıları
players = {}                   # player_id -> {"name": str, "score": int}  (sıra = katılım sırası)
player_by_ws = {}              # ws -> player_id

# --- Yeniden bağlanma ---
# Bağlantısı kopan oyuncu (telefon ekranı kilitlendi, sayfa yenilendi...) hemen
# silinmez: RECONNECT_GRACE saniye boyunca "çevrimdışı" bekler. Sayfa, katılırken
# aldığı gizli anahtarla (token) "resume" gönderirse aynı oyuncu olarak skoru,
# kartı ve rolüyle devam eder. Süre dolarsa oyuncu silinir ve on_player_left çağrılır.
def _grace_from_env(default=60.0):
    try:
        return max(0.0, float(os.environ.get("KLAN_RECONNECT_GRACE", default)))
    except ValueError:
        return default

RECONNECT_GRACE = _grace_from_env()
_tokens = {}                   # player_id -> gizli anahtar (yalnızca o oyuncunun sayfasına gönderilir)
_offline = {}                  # player_id -> silme zamanlayıcısı (asyncio.Task)

def is_online(pid):
    return pid in players and pid not in _offline

# --- Host / lobi sistemi ---
# Host, players sözlüğündeki ilk çevrimiçi oyuncudur: odaya ilk katılan. Host ayrılırsa
# (ya da bağlantısı koparsa) sıradaki oyuncu otomatik olarak host olur; host, yetkiyi
# başka birine devredebilir.
# Oyunlar, yalnızca host'un gönderebileceği mesaj tiplerini burada bildirir:
#     import lan.lan_server as lan_module
#     lan_module.HOST_ONLY_MESSAGES = {"start_game", "reset_game"}
# ve sayfada host'a ait butonlara data-host-only niteliği ekler.
HOST_ONLY_MESSAGES = set()

def host_id():
    """Şu anki host'un oyuncu kimliği (çevrimiçi kimse yoksa None)"""
    return next((pid for pid in players if pid not in _offline), None)

def is_host(ws):
    pid = player_by_ws.get(ws)
    return pid is not None and pid == host_id()

def build_payload(type_, **data):
    out = {"type": type_}
    out.update(data)
    return json.dumps(out, ensure_ascii=False)

# İsimler oyun sayfalarında HTML olarak gösteriliyor; HTML/JS'e dönüşebilecek
# karakterleri burada, tek noktada temizliyoruz.
_NAME_FORBIDDEN = set("<>&\"'`")
NAME_MAX_LEN = 24

def clean_name(raw):
    """Oyuncu adını güvenli hale getir (HTML karakterleri, kontrol karakterleri, uzunluk)"""
    if not isinstance(raw, str):
        raw = ""
    name = "".join(ch for ch in raw if ch.isprintable() and ch not in _NAME_FORBIDDEN)
    name = " ".join(name.split())[:NAME_MAX_LEN].strip()
    return name or "Guest"

async def broadcast(msg: str):
    dead = []
    for ws in list(clients):  # gönderim sırasında küme değişebilir
        try:
            await ws.send_str(msg)
        except:
            dead.append(ws)
    for ws in dead:
        await unregister(ws)

async def register(ws, player_name):
    """Bağlantıyı oyuncu olarak kaydet.

    Aynı bağlantı tekrar join/resume gönderirse yeni oyuncu açılmaz; mevcut
    oyuncu (skoru ve oyundaki rolüyle) korunur, sadece adı güncellenir.
    """
    import random
    name = clean_name(player_name)
    pid = player_by_ws.get(ws)
    if pid in players:
        players[pid]["name"] = name
    else:
        pid = f"p{random.randint(100000, 999999)}"
        while pid in players:
            pid = f"p{random.randint(100000, 999999)}"
        players[pid] = {"name": name, "score": 0}
        _tokens[pid] = secrets.token_urlsafe(16)
        player_by_ws[ws] = pid
    await send_state()
    await send_lobby()
    return pid

async def resume(ws, pid, token, name=None):
    """Bağlantısı kopan oyuncuyu bu yeni bağlantıya bağla.

    Anahtar tutmazsa (ya da oyuncu artık yoksa, ör. sunucu yeniden başladıysa)
    None döner; çağıran o zaman yeni oyuncu olarak kaydeder.
    """
    if not isinstance(pid, str) or not isinstance(token, str) or pid not in players:
        return None
    if not secrets.compare_digest(_tokens.get(pid, "").encode(), token.encode()):
        return None
    if player_by_ws.get(ws) not in (None, pid):
        return None  # bu bağlantı zaten başka bir oyuncu
    timer = _offline.pop(pid, None)
    if timer:
        timer.cancel()
    # Eski bağlantı hâlâ açık görünüyorsa (telefon uyandı ama sunucu kopmayı
    # henüz fark etmedi) onu bırak: oyuncu artık bu bağlantıda
    for old, owner in list(player_by_ws.items()):
        if owner == pid and old is not ws:
            player_by_ws.pop(old, None)
            clients.discard(old)
            asyncio.ensure_future(_close_quietly(old))
    player_by_ws[ws] = pid
    if isinstance(name, str) and name.strip():
        players[pid]["name"] = clean_name(name)
    await send_state()
    await send_lobby()
    return pid

async def _close_quietly(ws):
    try:
        await ws.close()
    except Exception:
        pass

async def unregister(ws):
    """Bağlantı kapandı: oyuncu RECONNECT_GRACE saniye çevrimdışı bekler, sonra silinir"""
    pid = player_by_ws.pop(ws, None)
    clients.discard(ws)
    if pid is None or pid not in players:
        return
    if RECONNECT_GRACE <= 0:
        await remove_player(pid)
        return
    _offline[pid] = asyncio.ensure_future(_expire(pid))
    try:
        await send_state()
        await send_lobby()   # host çevrimdışı kaldıysa yetki sıradakine geçer
    except Exception:
        pass

async def _expire(pid):
    try:
        await asyncio.sleep(RECONNECT_GRACE)
    except asyncio.CancelledError:
        return  # oyuncu geri döndü
    if _offline.get(pid) is asyncio.current_task():
        await remove_player(pid)

async def remove_player(pid):
    """Oyuncuyu odadan tamamen çıkar ve oyuna haber ver"""
    players.pop(pid, None)
    _tokens.pop(pid, None)
    timer = _offline.pop(pid, None)
    if timer and timer is not asyncio.current_task():
        timer.cancel()
    await _safe_call(on_player_left, pid)
    try:
        await send_state()
        await send_lobby()
    except Exception:
        pass

async def send_lobby():
    """Host'u ve oyuncu listesini herkese bildir (sayfalara eklenen ortak lobi scripti dinler)"""
    hid = host_id()
    await broadcast(build_payload(
        "lobby",
        host_id=hid,
        host_name=players[hid]["name"] if hid else None,
        players=[{"id": pid, "name": p["name"], "online": pid not in _offline}
                 for pid, p in players.items()],
    ))

async def transfer_host(target):
    """Host yetkisini target oyuncusuna ver (players sırasını yerinde değiştirir)"""
    if not is_online(target) or target == host_id():
        return False
    entries = list(players.items())
    players.clear()  # oyunlar bu sözlüğe doğrudan referans tutuyor: yeniden atama yok
    players[target] = dict(entries)[target]
    for pid, p in entries:
        if pid != target:
            players[pid] = p
    await send_state()
    await send_lobby()
    return True

async def send_state():
    """Oyun durumunu yayınla - alt sınıflar tarafından override edilebilir"""
    state = {
        "players": [{"id": pid, "name": p["name"], "score": p["score"]} for pid, p in players.items()],
    }
    await broadcast(build_payload("state", **state))

async def handle_game_message(ws, data):
    """Oyun mesajlarını işle - alt sınıflar tarafından override edilmeli"""
    pass

async def on_player_joined(ws, pid):
    """Oyuncu katıldıktan VEYA koptuktan sonra geri döndükten sonra çağrılır.

    Oyunlar override edip oyuncuya kendine özel durumunu (kartı, rolü, gizli
    bilgisi...) bu bağlantıya yeniden gönderir: sayfa yenilendiyse bunları bilmez.
    """
    pass

async def on_player_left(pid):
    """Oyuncu odadan tamamen çıktıktan sonra (players'tan silindikten sonra) çağrılır.

    Bağlantısı kopan oyuncu için RECONNECT_GRACE saniye geri dönmezse çağrılır.
    """
    pass

async def _safe_call(fn, *args):
    """Oyun kodundaki bir hatayı logla ama bağlantıyı koparma"""
    try:
        await fn(*args)
    except Exception:
        traceback.print_exc()

# --- WebSocket Handler ---
async def ws_handler(request):
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    clients.add(ws)
    await ws.send_str(build_payload("hello"))

    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                except:
                    continue
                typ = data.get("type")

                if typ in ("join", "resume"):
                    pid = None
                    if typ == "resume":   # sayfa kopup geri geldi: aynı oyuncu olarak devam et
                        pid = await resume(ws, data.get("pid"), data.get("token"), data.get("name"))
                    resumed = pid is not None
                    if not resumed:
                        pid = await register(ws, data.get("name"))
                    await ws.send_str(build_payload(
                        "joined", pid=pid, name=players[pid]["name"],
                        token=_tokens[pid], resumed=resumed,
                    ))
                    await _safe_call(on_player_joined, ws, pid)

                elif typ == "transfer_host":
                    if is_host(ws) and isinstance(data.get("to"), str):
                        await transfer_host(data["to"])

                elif typ in HOST_ONLY_MESSAGES and not is_host(ws):
                    await ws.send_str(build_payload(
                        "host_only", action=typ,
                        message="Bu işlemi sadece host yapabilir",
                    ))

                else:
                    # Diğer mesajları oyun logiğine gönder
                    # (hatalı bir mesaj oyuncunun bağlantısını koparmasın)
                    await _safe_call(handle_game_message, ws, data)

            elif msg.type == WSMsgType.ERROR:
                pass
            elif msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSED, WSMsgType.CLOSING):
                break
    except Exception as e:
        # Bağlantı hatalarını sessizce yönet
        pass
    finally:
        await unregister(ws)
        try:
            if not ws.closed:
                await ws.close()
        except:
            pass
    return ws

# Her oyun sayfasına eklenen ortak lobi katmanı:
#  - sayfanın WebSocket'ini dinleyerek kimin host olduğunu öğrenir,
#  - host değilsen data-host-only işaretli öğeleri, host isen data-guest-only
#    işaretli öğeleri gizler,
#  - köşede host bilgisini (host için "Host'u devret" seçeneğiyle) gösterir,
#  - sunucu bir işlemi "sadece host" diye reddederse uyarı gösterir.
LOBBY_SNIPPET = r"""
<style id="klan-lobby-style">
html.klan-guest [data-host-only] { display: none !important; }
html.klan-host [data-guest-only] { display: none !important; }
#klan-lobby { position: fixed; left: 10px; bottom: 10px; z-index: 2147483000; display: none;
  max-width: 240px; padding: 8px 12px; border-radius: 10px; background: rgba(12, 14, 24, .92);
  color: #f5f5f5; border: 1px solid rgba(255, 200, 60, .55); box-shadow: 0 4px 16px rgba(0,0,0,.45);
  font: 600 13px/1.35 'Segoe UI', system-ui, sans-serif; }
#klan-lobby small { display: block; font-weight: 400; opacity: .75; margin-top: 2px; }
#klan-lobby select { margin-top: 6px; width: 100%; padding: 4px; border-radius: 6px;
  background: #1f2433; color: #fff; border: 1px solid #3a4157; font: 400 12px system-ui, sans-serif; }
#klan-toast { position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%); z-index: 2147483001;
  display: none; padding: 10px 16px; border-radius: 10px; background: #b91c1c; color: #fff;
  font: 600 14px 'Segoe UI', system-ui, sans-serif; box-shadow: 0 4px 16px rgba(0,0,0,.4); }
#klan-toast.klan-ok { background: #15803d; }
#klan-toast.klan-wait { background: #b45309; }
</style>
<script>
(function () {
  var lobby = { me: null, host: null, hostName: null, players: [] };
  var sock = null;          // sayfanın en son açtığı WebSocket
  var joinedSock = null;    // oyuncu olarak kabul edilmiş bağlantı
  var leaving = false;      // sayfa kendi isteğiyle kapanıyor/yenileniyor
  var NativeWS = window.WebSocket;
  var KEY = 'klan-session';

  // Oturum (oyuncu kimliği + gizli anahtar) sekmeye özeldir: aynı bilgisayarda
  // iki sekme iki ayrı oyuncu olabilir, sayfa yenilenince ise aynı oyuncu kalır.
  function loadSession() {
    try { return JSON.parse(sessionStorage.getItem(KEY)) || null; } catch (e) { return null; }
  }
  function saveSession(s) {
    try { sessionStorage.setItem(KEY, JSON.stringify(s)); } catch (e) {}
  }

  function el(id, tag) {
    var e = document.getElementById(id);
    if (!e && document.body) { e = document.createElement(tag || 'div'); e.id = id; document.body.appendChild(e); }
    return e;
  }

  // ms verilmezse uyarı kalıcıdır (bağlantı geri gelene kadar)
  function toast(text, kind, ms, icon) {
    var t = el('klan-toast'); if (!t) return;
    t.textContent = ''; if (icon) { withIcon(t, icon, text); } else { t.textContent = text; } t.className = kind || ''; t.style.display = 'block';
    clearTimeout(toast.timer);
    if (ms !== 0) { toast.timer = setTimeout(function () { t.style.display = 'none'; }, ms || 2500); }
  }

  // Simge ayrı bir <span class="klan-icon"> içinde: oyunlar kendi temalarına göre gizleyebilir
  function withIcon(node, icon, text) {
    var i = document.createElement('span'); i.className = 'klan-icon'; i.textContent = icon + ' ';
    node.appendChild(i); node.appendChild(document.createTextNode(text));
  }

  function render() {
    var isHost = !!lobby.me && lobby.me === lobby.host;
    document.documentElement.classList.toggle('klan-guest', !isHost);
    document.documentElement.classList.toggle('klan-host', isHost);
    var box = el('klan-lobby'); if (!box) return;
    box.textContent = '';
    if (!lobby.me || !lobby.host) { box.style.display = 'none'; return; }
    box.style.display = 'block';
    var title = document.createElement('div');
    var note = document.createElement('small');
    if (isHost) {
      withIcon(title, '👑', 'Sen hostsun');
      note.textContent = 'Oyunu sen başlatır ve yönetirsin';
      box.appendChild(title); box.appendChild(note);
      var others = lobby.players.filter(function (p) { return p.id !== lobby.me && p.online !== false; });
      if (others.length) {
        var sel = document.createElement('select');
        var first = document.createElement('option');
        first.value = ''; first.textContent = "Host'u devret...";
        sel.appendChild(first);
        others.forEach(function (p) {
          var o = document.createElement('option'); o.value = p.id; o.textContent = p.name; sel.appendChild(o);
        });
        sel.onchange = function () {
          if (sel.value && sock && sock.readyState === 1) {
            sock.send(JSON.stringify({ type: 'transfer_host', to: sel.value }));
          }
        };
        box.appendChild(sel);
      }
    } else {
      withIcon(title, '👑', 'Host: ' + (lobby.hostName || '-'));
      note.textContent = 'Oyunu host başlatır';
      box.appendChild(title); box.appendChild(note);
    }
    var away = lobby.players.filter(function (p) { return p.online === false; })
                            .map(function (p) { return p.name; });
    if (away.length) {
      var w = document.createElement('small');
      withIcon(w, '📶', 'Bağlantısı koptu: ' + away.join(', ') + ' (bekleniyor)');
      box.appendChild(w);
    }
  }

  // Bağlantı koptu: sunucu tekrar cevap verince sayfayı yenile; yenilenen sayfa
  // kayıtlı oturumla otomatik olarak aynı oyuncu olarak geri katılır.
  function reconnect() {
    toast('Bağlantı koptu, yeniden bağlanılıyor...', 'klan-wait', 0, '📶');
    function attempt() {
      fetch(location.href, { cache: 'no-store' })
        .then(function (r) { if (r.ok) { leaving = true; location.reload(); } else { setTimeout(attempt, 2000); } })
        .catch(function () { setTimeout(attempt, 2000); });
    }
    setTimeout(attempt, 1000);
  }

  function KlanWebSocket(url, protocols) {
    var ws = protocols === undefined ? new NativeWS(url) : new NativeWS(url, protocols);
    sock = ws;
    // Sayfa "join" gönderirken elimizde oturum varsa onu "resume"a çevir:
    // sunucu anahtarı tanırsa aynı oyuncu olarak devam ederiz, tanımazsa normal katılım olur.
    var nativeSend = ws.send;
    ws.send = function (data) {
      if (typeof data === 'string' && data.indexOf('join') !== -1) {
        try {
          var m = JSON.parse(data), s = loadSession();
          if (m && m.type === 'join' && s && s.pid && s.token) {
            data = JSON.stringify({ type: 'resume', pid: s.pid, token: s.token, name: m.name || s.name });
          }
        } catch (e) {}
      }
      return nativeSend.call(ws, data);
    };
    ws.addEventListener('message', function (ev) {
      var m; try { m = JSON.parse(ev.data); } catch (e) { return; }
      if (m.type === 'joined') {
        lobby.me = m.pid; joinedSock = ws;
        if (m.token) { saveSession({ pid: m.pid, token: m.token, name: m.name }); }
        if (m.resumed) { toast('Tekrar bağlandın', 'klan-ok', undefined, '✅'); }
        render();
      }
      else if (m.type === 'lobby') {
        lobby.host = m.host_id; lobby.hostName = m.host_name; lobby.players = m.players || []; render();
      }
      else if (m.type === 'host_only') { toast(m.message || 'Bu işlemi sadece host yapabilir'); }
    });
    ws.addEventListener('close', function () {
      if (sock === ws) { lobby.me = null; render(); }
      if (joinedSock === ws && !leaving) { joinedSock = null; reconnect(); }
    });
    return ws;
  }
  KlanWebSocket.prototype = NativeWS.prototype;
  ['CONNECTING', 'OPEN', 'CLOSING', 'CLOSED'].forEach(function (k) { KlanWebSocket[k] = NativeWS[k]; });
  window.WebSocket = KlanWebSocket;

  // Sayfa yenilendiyse/geri açıldıysa: oyunun katıl butonuna (data-klan-join) kayıtlı
  // isimle (data-klan-name alanına yazarak) kendimiz basarız.
  function autoJoin() {
    var s = loadSession(); if (!s || !s.pid) return;
    var btn = document.querySelector('[data-klan-join]'); if (!btn) return;
    var input = document.querySelector('[data-klan-name]');
    if (input && s.name) { input.value = s.name; }
    if (sock && sock.readyState === 0) {
      sock.addEventListener('open', function () { btn.click(); }, { once: true });
    } else {
      btn.click();
    }
  }

  window.addEventListener('pagehide', function () { leaving = true; });
  window.addEventListener('beforeunload', function () { leaving = true; });
  window.addEventListener('load', function () { setTimeout(autoJoin, 0); });  // oyunun kendi load kodundan sonra
  document.documentElement.classList.add('klan-guest');  // kim olduğumuz belli olana kadar
  document.addEventListener('DOMContentLoaded', render);
})();
</script>
"""

def inject_lobby(index_html):
    """Ortak lobi katmanını sayfanın <head>'ine, oyunun kendi scriptlerinden önce ekle"""
    import re
    match = re.search(r"<head[^>]*>", index_html, re.IGNORECASE)
    if not match:
        return LOBBY_SNIPPET + index_html
    return index_html[:match.end()] + LOBBY_SNIPPET + index_html[match.end():]

def create_app(index_html=None):
    """LAN server uygulaması oluştur"""
    app = web.Application()

    if index_html:
        index_html = inject_lobby(index_html)
        async def index(request):
            return web.Response(text=index_html, content_type="text/html")
        app.router.add_get("/", index)
    
    app.router.add_get("/ws", ws_handler)
    return app

def get_local_ip():
    """LAN IP adresini bul (kontrol paneli de aynı yöntemi kullanır)"""
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))  # paket gönderilmez, sadece çıkış arayüzü seçilir
            return s.getsockname()[0]
        finally:
            s.close()
    except OSError:
        return "localhost"

def get_port(default=PORT):
    """Portu komut satırından (--port N) veya KLAN_PORT ortam değişkeninden al"""
    value = os.environ.get("KLAN_PORT")
    argv = sys.argv[1:]
    for i, arg in enumerate(argv):
        if arg == "--port" and i + 1 < len(argv):
            value = argv[i + 1]
        elif arg.startswith("--port="):
            value = arg.split("=", 1)[1]
    try:
        port = int(value) if value else default
    except ValueError:
        print(f"⚠️  Geçersiz port '{value}', {default} kullanılıyor")
        return default
    if not 1 <= port <= 65535:
        print(f"⚠️  Geçersiz port '{port}', {default} kullanılıyor")
        return default
    return port

def run_server(app=None, port=None):
    """Sunucuyu başlat (port verilmezse --port / KLAN_PORT / 8080)"""
    if app is None:
        app = create_app()
    if port is None:
        port = get_port()
    
    local_ip = get_local_ip()
    
    print(f"🌐 Sunucu başlatıldı!")
    print(f"📍 Yerel erişim: http://localhost:{port}")
    print(f"🌍 LAN erişimi: http://{local_ip}:{port}")
    print(f"🔗 Diğer cihazlar bu adresi kullanabilir: http://{local_ip}:{port}")
    print(f"⚠️  Eğer bağlanamıyorsa Windows Güvenlik Duvarı'nı kontrol edin")
    print("-" * 50)
    
    loop = asyncio.new_event_loop()
    loop.set_exception_handler(_quiet_disconnects)
    web.run_app(app, host=HOST, port=port, print=None, loop=loop)

def _quiet_disconnects(loop, context):
    """Windows'ta tarayıcı sekmeyi kapatıp/yenileyince asyncio'nun bastığı zararsız
    'WinError 10054 bağlantı zorla kapatıldı' uyarısını gizle; diğer hatalar aynen loglanır"""
    if isinstance(context.get("exception"), (ConnectionResetError, ConnectionAbortedError)):
        return
    loop.default_exception_handler(context)

if __name__ == "__main__":
    print("⚠️  Bu dosya doğrudan çalıştırılamaz. Bir oyun dosyası kullanın.")
