#!/usr/bin/env python3
# main.py
# LAN Oyun Kumanda Paneli

import os
import sys
import tkinter as tk
from tkinter import messagebox
import subprocess
import socket
import webbrowser

try:  # QR kod için (pip install qrcode Pillow); yoksa panel QR'sız çalışır
    import qrcode
    from PIL import Image, ImageTk
except ImportError:
    qrcode = None

class LANGameController:
    def __init__(self, root):
        self.root = root
        self.root.title("LAN Kumandası")
        self.root.geometry("400x700")
        self.root.configure(bg="#0B0F19")
        self.root.resizable(False, False)
        
        self.game_process = None
        self.server_running = False
        self.running_port = None
        self.selected_game = None
        self.qr_window = None
        self.qr_photo = None  # Tk görüntüsü çöp toplayıcıya gitmesin diye referans
        
        self.setup_ui()
        self.load_games()
        self.fit_window()

    def fit_window(self):
        """Pencereyi içeriğe göre boyutlandır (yüksek DPI ölçeklemede butonlar kesilmesin)"""
        self.root.update_idletasks()
        width = max(400, self.root.winfo_reqwidth())
        height = max(700, self.root.winfo_reqheight())
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        height = min(height, screen_h - 80)  # görev çubuğu + başlık çubuğu payı
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2 - 30)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def setup_ui(self):
        # Header
        header = tk.Frame(self.root, bg="#1F2937", height=80)
        header.pack(fill=tk.X, padx=20, pady=(20, 10))
        
        title = tk.Label(
            header,
            text="LAN KUMANDASI",
            font=("Segoe UI", 24, "bold"),
            bg="#1F2937",
            fg="#FFFFFF"
        )
        title.pack(pady=20)
        
        # Status Card
        status_frame = tk.Frame(self.root, bg="#1F2937", relief=tk.FLAT)
        status_frame.pack(fill=tk.X, padx=20, pady=10)
        
        tk.Label(
            status_frame,
            text="🌐 Sunucu Durumu",
            font=("Segoe UI", 12, "bold"),
            bg="#1F2937",
            fg="#9CA3AF"
        ).pack(pady=(15, 5))
        
        self.status_label = tk.Label(
            status_frame,
            text="⚪ KAPALI",
            font=("Segoe UI", 16, "bold"),
            bg="#1F2937",
            fg="#EF4444"
        )
        self.status_label.pack(pady=(0, 15))
        
        # IP Address
        ip_frame = tk.Frame(status_frame, bg="#1F2937")
        ip_frame.pack(pady=(0, 15))
        
        tk.Label(
            ip_frame,
            text="📡 IP Adresiniz:",
            font=("Segoe UI", 10),
            bg="#1F2937",
            fg="#9CA3AF"
        ).pack(side=tk.LEFT, padx=(0, 10))
        
        ip = self.get_local_ip()
        self.ip_label = tk.Label(
            ip_frame,
            text=ip,
            font=("Segoe UI", 11, "bold"),
            bg="#1F2937",
            fg="#10B981"
        )
        self.ip_label.pack(side=tk.LEFT)
        
        # Port Setting
        port_frame = tk.Frame(self.root, bg="#1F2937")
        port_frame.pack(fill=tk.X, padx=20, pady=10)
        
        tk.Label(
            port_frame,
            text="🔌 Port:",
            font=("Segoe UI", 11, "bold"),
            bg="#1F2937",
            fg="#FFFFFF"
        ).pack(side=tk.LEFT, padx=(15, 10))
        
        self.port_var = tk.StringVar(value="8080")
        port_entry = tk.Entry(
            port_frame,
            textvariable=self.port_var,
            font=("Segoe UI", 11),
            bg="#374151",
            fg="#FFFFFF",
            relief=tk.FLAT,
            insertbackground="#FFFFFF",
            width=8
        )
        port_entry.pack(side=tk.LEFT, padx=(0, 15), ipady=5)
        
        # Game Selection
        game_frame = tk.Frame(self.root, bg="#1F2937")
        game_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        tk.Label(
            game_frame,
            text="🎯 Oyun Seçimi",
            font=("Segoe UI", 12, "bold"),
            bg="#1F2937",
            fg="#FFFFFF"
        ).pack(pady=(15, 10))
        
        # Listbox with scrollbar
        list_frame = tk.Frame(game_frame, bg="#1F2937")
        list_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=(0, 15))
        
        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.games_listbox = tk.Listbox(
            list_frame,
            font=("Segoe UI", 12),
            bg="#374151",
            fg="#FFFFFF",
            selectbackground="#10B981",
            selectforeground="#FFFFFF",
            relief=tk.FLAT,
            height=5,
            yscrollcommand=scrollbar.set
        )
        self.games_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.games_listbox.yview)
        
        self.games_listbox.bind('<<ListboxSelect>>', self.on_game_select)
        
        # Control Buttons
        control_frame = tk.Frame(self.root, bg="#0B0F19")
        # Butonlar oyun listesinden önce yerleşir: yer azsa liste küçülür, butonlar kesilmez
        control_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=20, pady=(10, 20), before=game_frame)
        
        # Start Button
        self.start_btn = tk.Button(
            control_frame,
            text="▶ SUNUCUYU BAŞLAT",
            font=("Segoe UI", 13, "bold"),
            bg="#10B981",
            fg="#FFFFFF",
            activebackground="#059669",
            activeforeground="#FFFFFF",
            relief=tk.FLAT,
            cursor="hand2",
            command=self.toggle_server,
            height=2
        )
        self.start_btn.pack(fill=tk.X, pady=5)
        
        # Open Browser Button
        self.browser_btn = tk.Button(
            control_frame,
            text="🌐 TARAYICIYI AÇ",
            font=("Segoe UI", 11, "bold"),
            bg="#3B82F6",
            fg="#FFFFFF",
            activebackground="#2563EB",
            activeforeground="#FFFFFF",
            relief=tk.FLAT,
            cursor="hand2",
            command=self.open_browser,
            state=tk.DISABLED
        )
        self.browser_btn.pack(fill=tk.X, pady=5)

        # QR Code Button
        self.qr_btn = tk.Button(
            control_frame,
            text="📱 QR KOD (TELEFONLA KATIL)",
            font=("Segoe UI", 11, "bold"),
            bg="#8B5CF6",
            fg="#FFFFFF",
            activebackground="#7C3AED",
            activeforeground="#FFFFFF",
            relief=tk.FLAT,
            cursor="hand2",
            command=self.show_qr_window,
            state=tk.DISABLED
        )
        self.qr_btn.pack(fill=tk.X, pady=5)

        # Refresh Button
        refresh_btn = tk.Button(
            control_frame,
            text="↻ YENİLE",
            font=("Segoe UI", 10),
            bg="#374151",
            fg="#FFFFFF",
            activebackground="#4B5563",
            activeforeground="#FFFFFF",
            relief=tk.FLAT,
            cursor="hand2",
            command=self.load_games
        )
        refresh_btn.pack(fill=tk.X, pady=5)
        
        # Exit Button
        exit_btn = tk.Button(
            control_frame,
            text="✕ ÇIKIŞ",
            font=("Segoe UI", 10),
            bg="#EF4444",
            fg="#FFFFFF",
            activebackground="#DC2626",
            activeforeground="#FFFFFF",
            relief=tk.FLAT,
            cursor="hand2",
            command=self.quit_app
        )
        exit_btn.pack(fill=tk.X, pady=5)
        
    def get_local_ip(self):
        """Yerel IP adresini al"""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return "localhost"
    
    def load_games(self):
        """Oyunları yükle"""
        self.games_listbox.delete(0, tk.END)
        self.games = []
        
        games_dir = os.path.join(os.path.dirname(__file__), "games")
        
        if not os.path.exists(games_dir):
            self.games_listbox.insert(tk.END, "❌ Oyun bulunamadı!")
            return
        
        for file in os.listdir(games_dir):
            if file.endswith("_game.py"):
                game_name = file.replace("_game.py", "").upper()
                game_path = os.path.join(games_dir, file)
                
                self.games.append({
                    "name": game_name,
                    "file": file,
                    "path": game_path
                })
                
                self.games_listbox.insert(tk.END, f"🎲 {game_name}")
        
        if not self.games:
            self.games_listbox.insert(tk.END, "❌ Oyun bulunamadı!")
    
    def on_game_select(self, event):
        """Oyun seçildiğinde"""
        selection = self.games_listbox.curselection()
        if selection:
            idx = selection[0]
            if idx < len(self.games):
                self.selected_game = self.games[idx]
    
    def toggle_server(self):
        """Sunucuyu başlat/durdur"""
        if not self.server_running:
            self.start_server()
        else:
            self.stop_server()
    
    def start_server(self):
        """Sunucuyu başlat"""
        if not self.selected_game:
            messagebox.showwarning("Uyarı", "Lütfen önce bir oyun seçin!")
            return
        
        port = self.get_port()
        if port is None:
            messagebox.showwarning("Uyarı", "Port 1 ile 65535 arasında bir sayı olmalı!")
            return

        try:
            if getattr(sys, "frozen", False):
                # .exe içinde sys.executable K-LAN.exe'nin kendisidir;
                # oyunu --run-game moduyla aynı exe üzerinden başlat
                cmd = [sys.executable, "--run-game", self.selected_game['path']]
            else:
                cmd = [sys.executable, self.selected_game['path']]
            cmd += ["--port", str(port)]

            # Oyunu arka planda, seçilen portla başlat
            self.game_process = subprocess.Popen(
                cmd,
                cwd=os.path.dirname(__file__),
                creationflags=subprocess.CREATE_NEW_CONSOLE if os.name == 'nt' else 0
            )
            
            self.server_running = True
            self.running_port = port
            self.status_label.config(text="🟢 ÇALIŞIYOR", fg="#10B981")
            self.start_btn.config(
                text="⏹ SUNUCUYU DURDUR",
                bg="#EF4444",
                activebackground="#DC2626"
            )
            self.browser_btn.config(state=tk.NORMAL)
            self.qr_btn.config(state=tk.NORMAL)

            # Adres + QR kod penceresi (telefonla okutup katılmak için)
            self.show_qr_window()
            
        except Exception as e:
            messagebox.showerror("Hata", f"Sunucu başlatılamadı:\n{e}")
    
    def stop_server(self):
        """Sunucuyu durdur"""
        if self.game_process:
            self.kill_game_process(self.game_process)
            self.game_process = None
        
        self.server_running = False
        self.status_label.config(text="⚪ KAPALI", fg="#EF4444")
        self.start_btn.config(
            text="▶ SUNUCUYU BAŞLAT",
            bg="#10B981",
            activebackground="#059669"
        )
        self.browser_btn.config(state=tk.DISABLED)
        self.qr_btn.config(state=tk.DISABLED)
        self.close_qr_window()

        messagebox.showinfo("Durduruldu", "Sunucu kapatıldı.")
        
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

    def get_port(self):
        """Port alanını doğrula; geçersizse None döndür"""
        try:
            port = int(self.port_var.get().strip())
        except ValueError:
            return None
        return port if 1 <= port <= 65535 else None

    def lan_url(self):
        """Diğer cihazların bağlanacağı adres"""
        return f"http://{self.get_local_ip()}:{self.running_port}"

    @staticmethod
    def make_qr_image(data, size=260):
        """data için QR kod üret, size x size piksellik PIL görüntüsü döndür"""
        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=2)
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        img = img.get_image() if hasattr(img, "get_image") else img
        return img.convert("RGB").resize((size, size), Image.NEAREST)

    def show_qr_window(self):
        """Sunucu adresini ve QR kodunu gösteren pencere"""
        if not self.server_running:
            return
        if self.qr_window is not None and self.qr_window.winfo_exists():
            self.qr_window.deiconify()
            self.qr_window.lift()
            return

        url = self.lan_url()
        bg = "#0B0F19"
        win = tk.Toplevel(self.root)
        win.title("Telefonla Katıl")
        win.configure(bg=bg)
        win.resizable(False, False)
        win.transient(self.root)
        win.protocol("WM_DELETE_WINDOW", self.close_qr_window)
        self.qr_window = win

        game_name = self.selected_game["name"] if self.selected_game else "Oyun"
        tk.Label(win, text=f"🎮 {game_name} sunucusu çalışıyor", font=("Segoe UI", 13, "bold"),
                 bg=bg, fg="#FFFFFF").pack(padx=24, pady=(18, 6))
        tk.Label(win, text="Aynı Wi-Fi ağındaki telefonun kamerasıyla okut:",
                 font=("Segoe UI", 10), bg=bg, fg="#9CA3AF").pack(padx=24)

        if qrcode is not None:
            self.qr_photo = ImageTk.PhotoImage(self.make_qr_image(url))
            tk.Label(win, image=self.qr_photo, bg="#FFFFFF", bd=0).pack(padx=24, pady=12)
        else:
            tk.Label(win, text="(QR kod için: pip install qrcode Pillow)", font=("Segoe UI", 10),
                     bg=bg, fg="#F59E0B").pack(padx=24, pady=12)

        tk.Label(win, text=url, font=("Segoe UI", 14, "bold"), bg=bg, fg="#10B981").pack(padx=24)
        if url.startswith("http://localhost"):
            tk.Label(win, text="⚠️ Ağ bağlantısı bulunamadı; telefonlar bu adrese bağlanamaz.",
                     font=("Segoe UI", 9), bg=bg, fg="#F59E0B").pack(padx=24, pady=(4, 0))

        btns = tk.Frame(win, bg=bg)
        btns.pack(fill=tk.X, padx=24, pady=(12, 18))

        def copy_url():
            self.root.clipboard_clear()
            self.root.clipboard_append(url)
            copy_btn.config(text="✓ KOPYALANDI")

        copy_btn = tk.Button(btns, text="📋 ADRESİ KOPYALA", font=("Segoe UI", 10, "bold"),
                             bg="#3B82F6", fg="#FFFFFF", activebackground="#2563EB",
                             activeforeground="#FFFFFF", relief=tk.FLAT, cursor="hand2",
                             command=copy_url)
        copy_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 5), ipady=4)
        tk.Button(btns, text="KAPAT", font=("Segoe UI", 10, "bold"), bg="#374151", fg="#FFFFFF",
                  activebackground="#4B5563", activeforeground="#FFFFFF", relief=tk.FLAT,
                  cursor="hand2", command=self.close_qr_window).pack(
                      side=tk.LEFT, expand=True, fill=tk.X, padx=(5, 0), ipady=4)

        # Ana pencerenin ortasına yerleştir
        win.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_reqwidth()) // 2
        y = self.root.winfo_rooty() + 40
        win.geometry(f"+{max(0, x)}+{max(0, y)}")

    def close_qr_window(self):
        if self.qr_window is not None and self.qr_window.winfo_exists():
            self.qr_window.destroy()
        self.qr_window = None

    def open_browser(self):
        """Tarayıcıyı aç"""
        url = f"http://localhost:{self.running_port}"
        webbrowser.open(url)
    
    def quit_app(self):
        """Uygulamadan çık"""
        if self.server_running:
            if messagebox.askyesno("Çıkış", "Sunucu çalışıyor. Yine de çıkmak istiyor musunuz?"):
                self.stop_server()
                self.root.quit()
        else:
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
