#!/usr/bin/env python3
# main.py
# LAN Oyun Kumandası: ekranlı bir kumanda gibi çizilmiş kontrol paneli

import os
import sys
import tkinter as tk
from tkinter import messagebox, simpledialog
import subprocess
import socket
import webbrowser
import importlib.util
import re

from lan.qr import matrix as qr_matrix   # bağımlılıksız QR üretici

# --- Kumanda renkleri ---
BODY = "#2b2d31"        # kumanda gövdesi
BODY_EDGE = "#3a3d42"
BODY_SHADE = "#222428"
SCREEN_BEZEL = "#0d0e10"
SCREEN = "#101814"      # ekran camı
SCREEN_TEXT = "#d6efe2"
SCREEN_DIM = "#6f8a7c"
SCREEN_ON = "#5fd38d"
SCREEN_OFF = "#e0715f"
KEY = "#3b3e44"
KEY_PRESSED = "#2f3136"
KEY_EDGE = "#4a4e55"
KEY_TEXT = "#e9e9e4"
KEY_DIM = "#7b7f86"
RING = "#34373c"
POWER = "#c4452f"
POWER_ON = "#3f9e62"
ACCENT = "#e5a23a"

W, H = 360, 690
LABEL_FONT = ("Segoe UI Semibold", -12)
KEY_FONT = ("Segoe UI Semibold", -13)
SCREEN_FONT = ("Consolas", -13)


def rounded_rect(canvas, x1, y1, x2, y2, r, **kw):
    """Köşeleri yuvarlatılmış dikdörtgen (smooth poligon)"""
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(pts, smooth=True, **kw)


class Key:
    """Kumanda tuşu: tuval üstünde çizilmiş, basınca çöken, devre dışı kalabilen"""

    def __init__(self, ui, x, y, w, h, label, command, shape="rect", fill=KEY, text_fill=KEY_TEXT, font=KEY_FONT):
        self.ui, self.c, self.command = ui, ui.canvas, command
        self.fill, self.text_fill = fill, text_fill
        self.enabled = True
        tag = f"key{id(self)}"
        self.tag = tag
        if shape == "circle":
            r = w // 2
            self.shadow = self.c.create_oval(x - r, y - r + 3, x + r, y + r + 3, fill=BODY_SHADE, outline="", tags=tag)
            self.face = self.c.create_oval(x - r, y - r, x + r, y + r, fill=fill, outline=KEY_EDGE, width=1, tags=tag)
        else:
            self.shadow = rounded_rect(self.c, x - w / 2, y - h / 2 + 3, x + w / 2, y + h / 2 + 3, 12, fill=BODY_SHADE, outline="", tags=tag)
            self.face = rounded_rect(self.c, x - w / 2, y - h / 2, x + w / 2, y + h / 2, 12, fill=fill, outline=KEY_EDGE, width=1, tags=tag)
        self.text = self.c.create_text(x, y, text=label, fill=text_fill, font=font, tags=tag)
        self.pressed = False
        self.c.tag_bind(tag, "<ButtonPress-1>", self.on_press)
        self.c.tag_bind(tag, "<ButtonRelease-1>", self.on_release)
        self.c.tag_bind(tag, "<Enter>", lambda e: self.c.config(cursor="hand2" if self.enabled else ""))
        self.c.tag_bind(tag, "<Leave>", lambda e: self.c.config(cursor=""))

    def on_press(self, _e=None):
        if not self.enabled:
            return
        self.pressed = True
        self.c.move(self.face, 0, 2)
        self.c.move(self.text, 0, 2)
        self.c.itemconfig(self.face, fill=KEY_PRESSED if self.fill == KEY else self.fill)

    def on_release(self, _e=None):
        if not self.pressed:
            return
        self.pressed = False
        self.c.move(self.face, 0, -2)
        self.c.move(self.text, 0, -2)
        self.c.itemconfig(self.face, fill=self.fill)
        self.command()

    def set_enabled(self, on):
        self.enabled = on
        self.c.itemconfig(self.text, fill=self.text_fill if on else KEY_DIM)

    def set_label(self, label):
        self.c.itemconfig(self.text, text=label)

    def set_fill(self, fill):
        self.fill = fill
        self.c.itemconfig(self.face, fill=fill)


class LANGameController:
    def __init__(self, root):
        self.root = root
        self.root.title("LAN Kumandası")
        self.root.configure(bg=BODY)
        self.root.resizable(False, False)

        self.game_process = None
        self.server_running = False
        self.running_port = None
        self.selected_game = None
        self.games = []
        self.game_index = 0
        self.port = 8080
        self.qr_window = None
        self.flash_job = None

        self.setup_ui()
        self.load_games()
        self.fit_window()
        self.root.after(1000, self.watch_process)

    def fit_window(self):
        """Pencereyi ekranın ortasına koy"""
        self.root.update_idletasks()
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = max(0, (screen_w - W) // 2)
        y = max(0, (screen_h - H) // 2 - 30)
        self.root.geometry(f"{W}x{H}+{x}+{y}")

    # ------------------------------------------------------------------ arayüz
    def setup_ui(self):
        c = self.canvas = tk.Canvas(self.root, width=W, height=H, bg=BODY, highlightthickness=0)
        c.pack()

        # pencerenin kendisi kumandanın gövdesi: ayrı bir çerçeve çizilmez
        # kızılötesi göz + marka
        c.create_oval(W / 2 - 7, 30, W / 2 + 7, 44, fill="#1a0f12", outline="#4a2a30")
        c.create_text(W / 2, 62, text="K · L A N", fill="#8d9097", font=("Segoe UI Semibold", -11))

        # güç tuşu
        self.power_key = Key(self, W - 66, 46, 38, 38, "⏻", self.toggle_server, shape="circle",
                             fill=POWER, text_fill="#fff4ee", font=("Segoe UI Symbol", -17))
        c.create_text(W - 66, 76, text="YAYIN", fill=KEY_DIM, font=("Segoe UI", -9))

        # ekran
        rounded_rect(c, 40, 90, W - 40, 282, 18, fill=SCREEN_BEZEL, outline="#3f4247")
        rounded_rect(c, 50, 100, W - 50, 272, 10, fill=SCREEN, outline="")
        c.create_line(56, 103, W - 56, 103, fill="#1f2c25")   # cam yansıması
        self.scr_status = c.create_text(64, 120, anchor="w", text="", font=("Consolas", -12, "bold"))
        self.scr_port = c.create_text(W - 64, 120, anchor="e", text="", fill=SCREEN_DIM, font=("Consolas", -12))
        self.scr_slot = c.create_text(W / 2, 150, text="", fill=SCREEN_DIM, font=("Consolas", -11))
        self.scr_left = c.create_text(68, 186, text="‹", fill=SCREEN_DIM, font=("Consolas", -26))
        self.scr_right = c.create_text(W - 68, 186, text="›", fill=SCREEN_DIM, font=("Consolas", -26))
        self.scr_game = c.create_text(W / 2, 186, text="", fill=SCREEN_TEXT, font=("Segoe UI Semibold", -22))
        self.scr_addr = c.create_text(W / 2, 224, text="", fill=SCREEN_TEXT, font=("Consolas", -14))
        self.scr_hint = c.create_text(W / 2, 252, text="", fill=SCREEN_DIM, font=("Consolas", -11))

        # yön tuşları + OK
        cx, cy = W / 2, 398
        c.create_oval(cx - 92, cy - 92 + 4, cx + 92, cy + 92 + 4, fill=BODY_SHADE, outline="")
        c.create_oval(cx - 92, cy - 92, cx + 92, cy + 92, fill=RING, outline=KEY_EDGE)
        for dx, dy, glyph, step in ((0, -62, "▲", -1), (0, 62, "▼", 1), (-62, 0, "◀", -1), (62, 0, "▶", 1)):
            Key(self, cx + dx, cy + dy, 44, 44, glyph, lambda s=step: self.step_game(s), shape="circle",
                fill=RING, text_fill="#b9bcc2", font=("Segoe UI Symbol", -13))
        self.ok_key = Key(self, cx, cy, 78, 78, "BAŞLAT", self.toggle_server, shape="circle",
                          fill="#43474e", text_fill=KEY_TEXT, font=("Segoe UI Semibold", -12))
        c.create_text(cx, cy + 112, text="oyun seç  ·  OK ile başlat", fill=KEY_DIM, font=("Segoe UI", -10))

        # alt tuş takımı
        cols = (W / 2 - 96, W / 2, W / 2 + 96)
        self.qr_key = Key(self, cols[0], 562, 84, 46, "QR KOD", self.show_qr_window)
        self.browser_key = Key(self, cols[1], 562, 84, 46, "TARAYICI", self.open_browser)
        self.port_key = Key(self, cols[2], 562, 84, 46, "PORT", self.ask_port)
        self.copy_key = Key(self, cols[0], 622, 84, 46, "KOPYALA", self.copy_url)
        Key(self, cols[1], 622, 84, 46, "YENİLE", self.load_games)
        Key(self, cols[2], 622, 84, 46, "ÇIKIŞ", self.quit_app, text_fill="#f0a493")

        # hoparlör ızgarası
        for i in range(7):
            x = W / 2 - 36 + i * 12
            c.create_oval(x - 2, 664, x + 2, 668, fill="#1c1d20", outline="")

        # klavye kısayolları
        for seq, fn in (("<Up>", lambda e: self.step_game(-1)), ("<Left>", lambda e: self.step_game(-1)),
                        ("<Down>", lambda e: self.step_game(1)), ("<Right>", lambda e: self.step_game(1)),
                        ("<Return>", lambda e: self.toggle_server())):
            self.root.bind(seq, fn)

        self.refresh_screen()

    def refresh_screen(self, hint=None):
        c = self.canvas
        on = self.server_running
        c.itemconfig(self.scr_status, text="● YAYINDA" if on else "○ KAPALI", fill=SCREEN_ON if on else SCREEN_OFF)
        c.itemconfig(self.scr_port, text=f"PORT {self.running_port if on else self.port}")
        if self.games:
            g = self.games[self.game_index]
            c.itemconfig(self.scr_slot, text=f"OYUN {self.game_index + 1}/{len(self.games)}")
            name = g["title"]
            c.itemconfig(self.scr_game, text=name if len(name) <= 20 else name[:19] + "…")
        else:
            c.itemconfig(self.scr_slot, text="OYUN 0/0")
            c.itemconfig(self.scr_game, text="oyun yok")
        arrows = SCREEN_DIM if (len(self.games) > 1 and not on) else SCREEN
        c.itemconfig(self.scr_left, fill=arrows)
        c.itemconfig(self.scr_right, fill=arrows)
        c.itemconfig(self.scr_addr, text=self.lan_url().replace("http://", "") if on else f"{self.get_local_ip()}")
        if hint is None:
            hint = "telefonla katıl: QR KOD" if on else "OK ile sunucuyu başlat"
        c.itemconfig(self.scr_hint, text=hint)

        self.ok_key.set_label("DURDUR" if on else "BAŞLAT")
        self.ok_key.set_fill("#5a3a34" if on else "#43474e")
        self.power_key.set_fill(POWER_ON if on else POWER)
        for k in (self.qr_key, self.browser_key, self.copy_key):
            k.set_enabled(on)
        self.port_key.set_enabled(not on)

    def flash(self, text, ms=2500):
        """Ekranın alt satırında kısa bir bilgi göster"""
        self.refresh_screen(hint=text)
        if self.flash_job:
            self.root.after_cancel(self.flash_job)
        self.flash_job = self.root.after(ms, self.refresh_screen)

    # ------------------------------------------------------------------ oyunlar
    def get_local_ip(self):
        """Yerel IP adresini al"""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except OSError:
            return "localhost"

    def load_games(self):
        """games klasöründeki *_game.py dosyalarını yükle"""
        current = self.selected_game["file"] if self.selected_game else None
        self.games = []
        games_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "games")
        if os.path.exists(games_dir):
            for file in sorted(os.listdir(games_dir)):
                if file.endswith("_game.py"):
                    path = os.path.join(games_dir, file)
                    self.games.append({
                        "name": file.replace("_game.py", "").upper(),
                        "title": self.game_title(path),
                        "file": file,
                        "path": path,
                    })
        files = [g["file"] for g in self.games]
        self.game_index = files.index(current) if current in files else 0
        self.selected_game = self.games[self.game_index] if self.games else None
        if hasattr(self, "canvas"):
            self.flash(f"{len(self.games)} oyun bulundu" if self.games else "games klasöründe oyun yok")

    @staticmethod
    def game_title(path):
        """Oyun sayfasının <title>'ı (ör. "Bilgi Yarışması"); bulunamazsa dosya adı"""
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
            m = re.search(r"<title>([^<]+)</title>", text)
            if m:
                return m.group(1).strip()
        except OSError:
            pass
        return os.path.basename(path).replace("_game.py", "").replace("_", " ").title()

    def step_game(self, step):
        if self.server_running:
            self.flash("önce yayını durdur")
            return
        if not self.games:
            return
        self.game_index = (self.game_index + step) % len(self.games)
        self.selected_game = self.games[self.game_index]
        self.refresh_screen()

    # ------------------------------------------------------------------ sunucu
    def toggle_server(self):
        """Sunucuyu başlat/durdur"""
        if not self.server_running:
            self.start_server()
        else:
            self.stop_server()

    def ensure_server_packages(self):
        """Kaynak koddan çalışırken oyun sunucusunun ihtiyacı olan aiohttp kurulu mu?"""
        if getattr(sys, "frozen", False) or importlib.util.find_spec("aiohttp") is not None:
            return True
        if not messagebox.askyesno(
                "Eksik paket",
                "Oyun sunucusu için 'aiohttp' paketi gerekli ama bu Python'da kurulu değil.\n\n"
                "Şimdi kurulsun mu? (pip install -r requirements.txt)"):
            return False
        req = os.path.join(os.path.dirname(os.path.abspath(__file__)), "requirements.txt")
        self.flash("paketler kuruluyor...", 60000)
        self.root.update()
        result = subprocess.run([sys.executable, "-m", "pip", "install", "-r", req],
                                capture_output=True, text=True)
        importlib.invalidate_caches()
        if result.returncode != 0 or importlib.util.find_spec("aiohttp") is None:
            messagebox.showerror("Kurulum başarısız", (result.stderr or result.stdout)[-800:])
            self.refresh_screen()
            return False
        self.flash("paketler kuruldu")
        return True

    def start_server(self):
        """Sunucuyu başlat"""
        if not self.selected_game:
            messagebox.showwarning("Uyarı", "games klasöründe oyun bulunamadı!")
            return
        if not self.ensure_server_packages():
            return
        port = self.port
        try:
            if getattr(sys, "frozen", False):
                # .exe içinde sys.executable K-LAN.exe'nin kendisidir;
                # oyunu --run-game moduyla aynı exe üzerinden başlat
                cmd = [sys.executable, "--run-game", self.selected_game['path']]
            else:
                cmd = [sys.executable, self.selected_game['path']]
            cmd += ["--port", str(port)]

            self.game_process = subprocess.Popen(
                cmd,
                cwd=os.path.dirname(os.path.abspath(__file__)),
                creationflags=subprocess.CREATE_NEW_CONSOLE if os.name == 'nt' else 0
            )
            self.server_running = True
            self.running_port = port
            self.refresh_screen()
            self.show_qr_window()   # telefonla okutup katılmak için
        except Exception as e:
            messagebox.showerror("Hata", f"Sunucu başlatılamadı:\n{e}")

    def stop_server(self, notice="yayın durduruldu"):
        """Sunucuyu durdur"""
        if self.game_process:
            self.kill_game_process(self.game_process)
            self.game_process = None
        self.server_running = False
        self.close_qr_window()
        self.flash(notice)

    def watch_process(self):
        """Oyun sunucusu kendi kendine kapandıysa (hata, pencere kapatıldı) ekranda göster"""
        if self.server_running and self.game_process and self.game_process.poll() is not None:
            code = self.game_process.returncode
            self.game_process = None
            self.stop_server(notice=f"sunucu kapandı (kod {code})" if code else "sunucu kapandı")
        self.root.after(1000, self.watch_process)

    @staticmethod
    def kill_game_process(proc):
        """Oyun sunucusunu alt süreçleriyle birlikte kapat.

        Tek dosyalık .exe'de sunucu, başlatıcı sürecin altında ikinci bir
        süreçte çalışır; yalnızca terminate() onu kapatmaz ve port dolu kalır.
        """
        if proc.poll() is not None:
            return
        if os.name == 'nt':
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        else:
            proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    def ask_port(self):
        value = simpledialog.askinteger("Port", "Sunucu portu (1-65535):", parent=self.root,
                                        initialvalue=self.port, minvalue=1, maxvalue=65535)
        if value:
            self.port = value
            self.refresh_screen()

    def lan_url(self):
        """Diğer cihazların bağlanacağı adres"""
        return f"http://{self.get_local_ip()}:{self.running_port}"

    def copy_url(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.lan_url())
        self.flash("adres kopyalandı")

    def open_browser(self):
        webbrowser.open(f"http://localhost:{self.running_port}")

    # ------------------------------------------------------------------ QR
    def show_qr_window(self):
        """Sunucu adresini ve QR kodunu gösteren pencere"""
        if not self.server_running:
            return
        if self.qr_window is not None and self.qr_window.winfo_exists():
            self.qr_window.deiconify()
            self.qr_window.lift()
            return

        url = self.lan_url()
        win = tk.Toplevel(self.root)
        win.title("Telefonla Katıl")
        win.configure(bg=BODY)
        win.resizable(False, False)
        win.transient(self.root)
        win.protocol("WM_DELETE_WINDOW", self.close_qr_window)
        self.qr_window = win

        game_name = self.selected_game["title"] if self.selected_game else "Oyun"
        tk.Label(win, text=f"{game_name} yayında", font=("Segoe UI Semibold", -18),
                 bg=BODY, fg=KEY_TEXT).pack(padx=26, pady=(20, 2))
        tk.Label(win, text="Aynı Wi-Fi'daki telefonun kamerasıyla okut",
                 font=("Segoe UI", -12), bg=BODY, fg="#a3a7ad").pack(padx=26)

        mods = qr_matrix(url)
        quiet = 4
        n = len(mods) + quiet * 2
        cell = max(4, 264 // n)
        side = n * cell
        qr = tk.Canvas(win, width=side, height=side, bg="#ffffff", highlightthickness=0)
        for y, row in enumerate(mods):
            for x, dark in enumerate(row):
                if dark:
                    x0, y0 = (x + quiet) * cell, (y + quiet) * cell
                    qr.create_rectangle(x0, y0, x0 + cell, y0 + cell, fill="#000000", outline="")
        qr.pack(padx=26, pady=14)

        tk.Label(win, text=url.replace("http://", ""), font=("Consolas", -18, "bold"),
                 bg=BODY, fg=SCREEN_ON).pack(padx=26)
        if "localhost" in url:
            tk.Label(win, text="Ağ bağlantısı bulunamadı; telefonlar bu adrese bağlanamaz.",
                     font=("Segoe UI", -11), bg=BODY, fg=ACCENT).pack(padx=26, pady=(4, 0))

        btns = tk.Frame(win, bg=BODY)
        btns.pack(fill=tk.X, padx=26, pady=(14, 20))
        style = dict(font=("Segoe UI Semibold", -13), relief=tk.FLAT, cursor="hand2", bd=0,
                     bg=KEY, fg=KEY_TEXT, activebackground=KEY_PRESSED, activeforeground=KEY_TEXT)

        def copy_url():
            self.copy_url()
            copy_btn.config(text="Kopyalandı")

        copy_btn = tk.Button(btns, text="Adresi kopyala", command=copy_url, **style)
        copy_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 5), ipady=6)
        tk.Button(btns, text="Kapat", command=self.close_qr_window, **style).pack(
            side=tk.LEFT, expand=True, fill=tk.X, padx=(5, 0), ipady=6)

        # kumandanın yanına yerleştir
        win.update_idletasks()
        x = self.root.winfo_rootx() + W + 12
        if x + win.winfo_reqwidth() > self.root.winfo_screenwidth():
            x = max(0, self.root.winfo_rootx() - win.winfo_reqwidth() - 12)
        win.geometry(f"+{x}+{max(0, self.root.winfo_rooty() + 40)}")

    def close_qr_window(self):
        if self.qr_window is not None and self.qr_window.winfo_exists():
            self.qr_window.destroy()
        self.qr_window = None

    def quit_app(self):
        """Uygulamadan çık"""
        if self.server_running:
            if not messagebox.askyesno("Çıkış", "Sunucu çalışıyor. Yine de çıkmak istiyor musunuz?"):
                return
            self.stop_server()
        self.root.quit()


def run_game_mode():
    """`--run-game <oyun.py> [--port N]` verildiyse oyunu bu süreçte çalıştır.

    .exe sürümünde ayrı bir Python yorumlayıcısı olmadığı için kontrol paneli
    oyun sunucusunu bu modla kendi exe'si üzerinden başlatır.
    """
    if "--run-game" not in sys.argv:
        return False
    idx = sys.argv.index("--run-game")
    if idx + 1 >= len(sys.argv):
        sys.exit("Kullanım: --run-game <oyun_dosyası.py> [--port N]")
    game_path = sys.argv[idx + 1]
    sys.argv = [game_path] + sys.argv[idx + 2:]

    import runpy
    runpy.run_path(game_path, run_name="__main__")
    return True


if __name__ == "__main__":
    if run_game_mode():
        sys.exit(0)

    root = tk.Tk()
    app = LANGameController(root)
    root.protocol("WM_DELETE_WINDOW", app.quit_app)
    root.mainloop()
