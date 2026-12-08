# 🎮 K-LAN - LAN Çok Oyunculu Oyun Platformu

Yerel ağ (LAN) üzerinden arkadaşlarınızla çok oyunculu oyunlar oynayabileceğiniz modüler bir platform. Tombala, Bilgi Yarışması, Trust No One ve diğer oyunları LAN üzerinden oynayın!

## 🚀 Hızlı Başlangıç

### Windows Kullanıcıları İçin (Python'suz!)

1. **K-LAN.exe** dosyasını çift tıklayın
2. Oyun menüsünden bir oyun seçin
3. Başlayın!

*Not: .exe dosyası yoksa `build.bat` dosyasına çift tıklayarak oluşturabilirsiniz.*

### Python ile Başlatma

**Seçenek 1 - Hızlı Başlatma (.bat dosyası)**
- **K-LAN.bat** dosyasına çift tıklayın

**Seçenek 2 - Manuel**
```powershell
python main.py
```

## 📁 Proje Yapısı

```
K-LAN/
├── main.py                    # Ana arayüz - oyun seçici
├── K-LAN.bat                  # Hızlı başlatma dosyası
├── build.bat                  # .exe oluşturma scripti
├── logo.jpg                   # Proje logosu
├── requirements.txt           # Python bağımlılıkları
├── LICENSE                    # Lisans
├── README.md                  # Bu dosya
├── build-tools/               # .exe oluşturma araçları
│   ├── build_exe.py          # Ana build scripti
│   ├── convert_logo_to_icon.py  # Logo dönüştürücü
│   ├── BUILD_INSTRUCTIONS.md # Detaylı kılavuz
│   └── README.md             # Build tools dökümantasyonu
├── games/                     # Oyun modülleri
│   ├── tombala_game.py       # Tombala (Bingo) oyunu
│   ├── kkm_game.py           # Kiss-Kill-Marry oyunu
│   ├── trustnoone_game.py    # Trust No One (sosyal dedüksiyon)
│   ├── money_bags_game.py    # Money Bags (para saklama / tahmin)
│   ├── bilgi_yarismasi_game.py  # Bilgi Yarışması (çoktan seçmeli)
│   ├── character.txt         # KKM karakter listesi
│   ├── sorular.txt           # Bilgi Yarışması soruları
│   └── README.md             # Oyun dökümantasyonu
└── lan/                       # LAN server altyapısı
    ├── lan_server.py         # WebSocket sunucu
    └── README.md             # Sunucu dökümantasyonu
```

## ✨ Özellikler

- **Tek Tıkla Başlatma**: Windows .exe desteği - Python yüklemeye gerek yok!
- **Modüler Oyun Sistemi**: Yeni oyunlar kolayca eklenebilir
- **LAN Desteği**: Aynı ağdaki tüm cihazlardan oynanabilir
- **WebSocket Tabanlı**: Gerçek zamanlı çok oyunculu deneyim
- **Web Arayüzü**: Tarayıcıdan oynanır, kurulum gerektirmez
- **Telefonla Katılım**: Paneldeki QR kodu okutup odaya girin
- **Host / Lobi**: Oyunu yalnızca host başlatır ve yönetir
- **Kopunca Geri Dönme**: Bağlantısı kopan oyuncu skoru, kartı ve rolüyle geri döner
- **Cross-Platform**: Windows, macOS, Linux desteği
- **Özelleştirilebilir**: `character.txt` ile karakter listesini düzenleyin

## 📋 Gereksinimler

### .EXE Dosyası Kullanıyorsanız
- ❌ Hiçbir şey gerekmez! Sadece çift tıklayın.

### Python ile Çalıştırıyorsanız
- Python 3.8+ (Windows, macOS veya Linux)

## 📦 Kurulum

### Windows - .EXE Kullanıcıları (Python Gerektirmez!)

1. **`build.bat`** dosyasına çift tıklayın
2. .exe oluşturulmasını bekleyin
3. **`dist\K-LAN.exe`** dosyası oluşacak
4. Bu dosyayı çift tıklayın - hazır!

**Veya:** Hazır .exe dosyasını edinin ve çift tıklayın.

Detaylı bilgi için: [build-tools/BUILD_INSTRUCTIONS.md](build-tools/BUILD_INSTRUCTIONS.md)

### Python ile Kullanım

#### Windows PowerShell

```powershell
# Proje klasörüne girin
cd "C:\Users\polis\Desktop\K-LAN"

# Gerekli bağımlılıkları yükleyin
pip install -r requirements.txt

# Hızlı başlatma
.\K-LAN.bat

# Veya manuel
python main.py
```

#### Linux/macOS

```bash
# Proje klasörüne girin
cd ~/Desktop/K-LAN

# Gerekli bağımlılıkları yükleyin
pip install -r requirements.txt

# Ana menüyü başlatın
python3 main.py
```

## 🎯 Kullanım

### 🖱️ Yöntem 1: Tek Tıklama (ÖNERİLEN)

**Windows .exe ile:**
- **K-LAN.exe** dosyasına çift tıklayın

**Python .bat ile:**
- **K-LAN.bat** dosyasına çift tıklayın

### ⌨️ Yöntem 2: Komut Satırı

**Ana Menüden Oyun Başlatma:**
```powershell
python main.py
```

Ekranlı bir kumanda açılır: yön tuşlarıyla (ya da klavyedeki ok tuşlarıyla) oyunu seçin,
ortadaki **OK** tuşuyla (ya da Enter) sunucuyu başlatın. Sunucu kapanırsa kumanda ekranı bunu gösterir.
`aiohttp` kurulu değilse kumanda bunu söyler ve tek tıkla kurmayı önerir.

**Doğrudan Oyun Başlatma:**
```powershell
# KKM oyunu
python games/kkm_game.py

# Tombala oyunu
python games/tombala_game.py

# Trust No One
python games/trustnoone_game.py

# Money Bags
python games/money_bags_game.py

# Bilgi Yarışması
python games/bilgi_yarismasi_game.py
```

Port vermek için `--port` kullanın (varsayılan 8080):

```powershell
python games/tombala_game.py --port 9000
```

### 3️⃣ Oyuna Katılma

1. Panelden sunucuyu başlatınca LAN adresi ve bir **QR kod** açılır
   (sonradan kumandadaki **QR KOD** tuşuyla tekrar açabilirsiniz; QR için ek paket gerekmez)
2. Aynı Wi-Fi ağındaki telefonla QR kodu okutun ya da adresi tarayıcıya yazın
3. İsminizi yazıp odaya katılın
4. Host oyunu başlattığında oyun başlar!

### 👑 Host ve Lobi

- Odaya **ilk katılan oyuncu host** olur; sol alt köşede kimin host olduğu görünür.
- Oyunu başlatma, yeni tur / yeni oyun ve (Tombala'da) sayı çekme **yalnızca host'tadır**.
  Bu butonlar diğer oyunculara gösterilmez, sunucu da yalnızca host'tan kabul eder.
- Host ayrılırsa sıradaki oyuncu otomatik olarak host olur.
- Host, köşedeki **"Host'u devret"** listesinden yetkiyi başka bir oyuncuya verebilir.

### 📶 Bağlantı Koparsa

Telefonun ekranı kilitlenirse, tarayıcı arka plana atılırsa ya da sayfa yenilenirse
oyuncu oyundan düşmez:

- Bağlantısı kopan oyuncu **60 saniye** boyunca yerini korur. Köşedeki kutuda
  "📶 Bağlantısı koptu: ..." olarak görünür.
- Sayfa, sunucuya tekrar ulaşınca kendiliğinden yenilenir ve oyuncuyu **aynı kişi olarak**
  geri sokar: skoru, Tombala kartı, Trust No One rolü, Money Bags'te parayı sakladığı torba korunur.
- Kopan oyuncu host ise, o dönene kadar host yetkisi sıradaki oyuncuya geçer; dönünce geri alır.
- 60 saniye içinde dönmeyen oyuncu odadan çıkarılır. Süreyi `KLAN_RECONNECT_GRACE`
  ortam değişkeniyle (saniye) değiştirebilirsiniz.
- Oturum sekmeye özeldir: aynı bilgisayarda iki sekme açarak iki ayrı oyuncu olabilirsiniz.
  Sunucu yeniden başlatılırsa sayfa aynı isimle yeni oyuncu olarak girer.

## 🎮 Mevcut Oyunlar

### 🕵️ Trust No One

Among Us tarzı sosyal dedüksiyon oyunu! Crew üyeleri görevleri tamamlamaya çalışırken, Saboteur onları sabote etmeye çalışır.

**Rol Sistemi:**
- **Crew (Mürettebat)**: Görevleri tamamla, Saboteur'ü bul
- **Saboteur**: Görevleri sabote et, yakalanma!

**Nasıl Oynanır:**
1. Minimum 3 oyuncu gerekli
2. Rastgele bir oyuncu Saboteur rolünü alır
3. Her turda görev kartları gösterilir
4. Oyuncular "DO" veya "SKIP" seçebilir (Saboteur "SABOTAGE" yapabilir)
5. Sabotaj olursa ilerleme azalır
6. Her turdan sonra oylama - kim şüpheli?
7. Saboteur'ü bulun veya görevleri tamamlayın!

**Kazanma Koşulları:**
- **💋 Crew Kazanır**: İlerleme %100'e ulaşırsa VEYA Saboteur elenir
- **Saboteur Kazanır**: Crew sayısı 1 veya daha aza inerse

### 🎲 Tombala (Bingo)

Klasik Türk tombala oyunu! Her oyuncu 3 satır, 9 sütunluk bir kart alır. Sayılar çekilir ve kartınızdaki sayıları işaretlersiniz.

**Kazanma Koşulları:**
- **1. Çinko**: İlk satırı tamamlayan (10 puan)
- **2. Çinko**: İki satırı tamamlayan (20 puan)  
- **Tombala**: Tüm kartı tamamlayan (50 puan)

**Nasıl Oynanır:**
1. Oyuna katılın
2. "Oyunu Başlat" butonuna tıklayın
3. Otomatik olarak sayılar çekilmeye başlar (3 saniyede bir)
4. Kartınızda çekilen sayılar yeşil ile işaretlenir
5. Bir satırı tamamladığınızda "1. Çinko!" butonuna tıklayın
6. İki satırı tamamladığınızda "2. Çinko!" butonuna tıklayın
7. Tüm kartı tamamladığınızda "TOMBALA!" butonuna tıklayın

### 🧠 Bilgi Yarışması

Çoktan seçmeli bilgi yarışması: soru herkesin telefonunda aynı anda çıkar.

**Nasıl Oynanır:**
1. Host lobide soru sayısını (5 / 10 / 15 / 20) seçip yarışmayı başlatır
2. Her soru için 20 saniye vardır; herkes 4 şıktan birini seçer (cevap değiştirilemez)
3. Herkes cevaplayınca ya da süre dolunca doğru cevap, kim neyi seçti ve sıralama gösterilir
4. Host "Sonraki Soru" ile devam eder; son sorudan sonra sonuç tablosu çıkar

**Puan Sistemi:**
- Doğru cevap: 500 ile 1000 puan arası (ne kadar hızlıysanız o kadar çok)
- Yanlış ya da boş: 0 puan

**Kendi sorularınızı ekleyin:** `games/sorular.txt` dosyasına her satıra bir soru yazın:

```
Türkiye'nin başkenti neresidir? | Ankara | İstanbul | İzmir | Bursa
```

İlk cevap doğru olandır; oyunda şıkların sırası karıştırılır. 2-4 cevap yazılabilir.
Dosya her yeni yarışmada yeniden okunur, sunucuyu kapatmanıza gerek yoktur.

### 💰 Money Bags

İki kişilik saklama-bulma oyunu: biri parayı saklar, diğeri bulmaya çalışır.

**Nasıl Oynanır:**
1. En az 2 oyuncu gerekli; host oyunu başlatır (odadaki ilk iki oyuncu oynar)
2. **Saklayan**, 10 torbadan birine tıklayarak parayı saklar
3. Saklayan, torbaları sürükleyerek karıştırabilir (fareyle ya da telefonda parmakla)
4. **Tahminci** torbalara tıklayarak parayı arar; yanlış torbalar elenir
5. Her turdan sonra roller değişir

**Puan Sistemi:**
- Tahminci parayı bulursa: 10 puan
- Tek torba kalana kadar bulunamazsa saklayan kazanır: 5 puan

### Kiss · Kill · Marry (Valorant Edition)

3 karakter arasından birini öpmek, birini öldürmek, biriyle evlenmek için seçim yapın. Diğer oyuncularla aynı seçimleri yaparsanız puan kazanırsınız!

**Puan Sistemi:**
- Aynı Kiss seçimi: 1 puan
- Aynı Kill seçimi: 1 puan  
- Aynı Marry seçimi: 2 puan

## 🔧 Yeni Oyun Ekleme

1. `games/` klasöründe `yeni_oyun_game.py` dosyası oluşturun
2. `lan.lan_server` modülünü import edin
3. Oyun mantığınızı yazın ve `main()` fonksiyonu ekleyin
4. Ana menüden otomatik olarak görünecektir!

Örnek şablon:

```python
# games/yeni_oyun_game.py
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from lan.lan_server import create_app, run_server
import lan.lan_server as lan_module

async def handle_game_message(ws, data):
    if data.get("type") == "start_game":
        ...  # oyunu başlat

async def on_player_joined(ws, pid):
    # Katılan ya da bağlantısı kopup GERİ DÖNEN oyuncu: sayfası yenilenmiş olabilir,
    # ona özel bilgileri (kart, rol...) bu bağlantıya yeniden gönderin
    ...

lan_module.handle_game_message = handle_game_message
lan_module.on_player_joined = on_player_joined
# Yalnızca host'un gönderebileceği mesajlar (diğerleri sunucuda reddedilir)
lan_module.HOST_ONLY_MESSAGES = {"start_game"}

# Oyun HTML'i:
#  - host'a ait butonlara data-host-only, yalnızca misafirlerin göreceği metinlere data-guest-only
#  - isim kutusuna data-klan-name, katıl butonuna data-klan-join ekleyin: sayfa yenilenince
#    ortak katman kayıtlı isimle bu butona kendisi basar ve oyuncu aynı kişi olarak geri döner
INDEX_HTML = """<!doctype html>
<html><head>...</head><body>
  <input id="name" data-klan-name> <button data-klan-join onclick="...">Katıl</button>
  <button data-host-only onclick="...">Oyunu Başlat</button>
  <p data-guest-only>Oyunu host başlatacak</p>
</body></html>
"""

def main():
    app = create_app(INDEX_HTML)  # ortak lobi katmanı sayfaya otomatik eklenir
    run_server(app)               # port: --port N, yoksa 8080

if __name__ == "__main__":
    main()
```

## 🛠️ Sorun Giderme

**Bağlantı problemi yaşıyorsanız:**

1. Aynı Wi-Fi ağına bağlı olduğunuzdan emin olun. Misafir ağları ve bazı modemlerin
   "AP/istemci yalıtımı" ayarı cihazların birbirini görmesini engeller.
2. Windows Güvenlik Duvarı'nı kontrol edin: sunucu ilk açıldığında çıkan izin penceresinde
   **Özel ağlar**a izin verin. Ağınız "Ortak" olarak işaretliyse telefonlar bağlanamaz.
3. Kullandığınız portun açık olduğundan emin olun (varsayılan 8080; kumandadaki **PORT**
   tuşundan ya da `--port` ile değiştirilebilir).

**"Port kullanımda" hatası alıyorsanız:**

Başka bir program (ya da açık kalmış eski bir sunucu) aynı portu kullanıyordur.
Kumandadaki **PORT** tuşuyla başka bir sayı (ör. 8081) girip sunucuyu yeniden başlatın.

**Karakter listesini değiştirmek için:**

`games/character.txt` dosyasını düzenleyin. Her satıra bir karakter adı yazın.

**Bilgi Yarışması sorularını değiştirmek için:**

`games/sorular.txt` dosyasını düzenleyin (biçim yukarıda). Hatalı satırlar sunucu
konsolunda uyarıyla atlanır.

## 🤝 Katkıda Bulunma

Yeni oyun fikirleri ve geliştirmeler için pull request göndermekten çekinmeyin!

1. Bir fork oluşturun
2. Yeni bir dal (branch) açın: `git checkout -b feature/yenilik`
3. Değişikliklerinizi yapın ve commit atın
4. Bir Pull Request (PR) oluşturun

## 📝 Lisans

Bu proje MIT Lisansı ile lisanslanmıştır. Ayrıntılar için [LICENSE](LICENSE) dosyasına bakın.

---

**İyi oyunlar! 🎮✨**

