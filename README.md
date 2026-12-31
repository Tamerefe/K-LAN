<div align="center">

# K-LAN

**Aynı Wi-Fi'daki arkadaşlarınla telefondan oynanan parti oyunları.**
Bilgisayarda bir kumanda açılır, herkes QR kodu okutup tarayıcıdan katılır. Uygulama kurmak yok, internet gerekmez.

**Türkçe** · [English](README.en.md)

![K-LAN: kumanda paneli, telefonda Tombala, Trust No One](docs/images/hero.jpg)

</div>

---

## İçindekiler

- [Nasıl çalışır?](#nasıl-çalışır)
- [Oyunlar](#oyunlar)
- [Kurulum](#kurulum)
- [Kumanda tuşları](#kumanda-tuşları)
- [Host, lobi ve bağlantı kopması](#host-lobi-ve-bağlantı-kopması)
- [Kendi sorularını ve karakterlerini ekle](#kendi-sorularını-ve-karakterlerini-ekle)
- [Sorun giderme](#sorun-giderme)
- [Yeni oyun eklemek](#yeni-oyun-eklemek)
- [Proje yapısı](#proje-yapısı)

---

## Nasıl çalışır?

<table>
<tr>
<td align="center" width="33%"><img src="docs/images/panel-off.png" width="210" alt="Kumanda paneli"></td>
<td align="center" width="33%"><img src="docs/images/qr.png" width="230" alt="QR kod penceresi"></td>
<td align="center" width="33%"><img src="docs/images/bilgi-phone.jpg" width="210" alt="Telefonda oyun"></td>
</tr>
<tr>
<td><b>1. Oyunu seç</b><br>Bilgisayarda <code>K-LAN.exe</code>'yi aç. Yön tuşlarıyla oyunu seç, ortadaki <b>BAŞLAT</b>'a bas.</td>
<td><b>2. QR'ı okut</b><br>Sunucu açılınca QR kod çıkar. Aynı Wi-Fi'daki telefonlar kamerayla okutur.</td>
<td><b>3. Oyna</b><br>Herkes ismini yazıp odaya girer. İlk giren <b>host</b> olur ve oyunu başlatır.</td>
</tr>
</table>

- Oyunlar tarayıcıda çalışır: telefon, tablet ya da bilgisayar, hepsi olur.
- Her şey yerel ağda kalır. İnternet bağlantısı gerekmez.
- Telefonun ekranı kilitlenirse ya da sayfa yenilenirse oyuncu oyundan düşmez, kaldığı yerden devam eder.

---

## Oyunlar

| Oyun | Oyuncu | Süre | Kısaca |
|---|---|---|---|
| [Tombala](#tombala) | 2+ | 15–30 dk | Yılbaşı masası: kart, fasulye, pul torbası |
| [Bilgi Yarışması](#bilgi-yarışması) | 1+ | 5–15 dk | Çoktan seçmeli, hızlı olan çok puan alır |
| [OK mu NOK mu?](#ok-mu-nok-mu) | 2+ | 5–15 dk | Bu davranış olur mu, olmaz mı? Gizli oy, açık sonuç |
| [Trust No One](#trust-no-one) | 3+ | 10–20 dk | Aranızdaki sabotajcıyı bulun |
| [Kiss · Kill · Marry](#kiss--kill--marry) | 2+ | istediğin kadar | Çoğunlukla aynı seçen puan alır |
| [Money Bags](#money-bags) | 2 | 5–10 dk | Biri parayı keseye saklar, diğeri arar |

### Tombala

![Tombala](docs/images/tombala.jpg)

Klasik Türk tombalası. Herkese 3 satırlık bir kart verilir; host torbadan pul çeker
(ya da pullar 3 saniyede bir kendiliğinden çekilir). Çekilen sayılar kartında fasulyeyle işaretlenir.

- **1. Çinko**: bir satırı tamamla, düğmeye bas (10 puan)
- **2. Çinko**: iki satırı tamamla (20 puan)
- **Tombala**: bütün kart (50 puan)

Erken basarsan sunucu kontrol eder ve "henüz değil" der; puan yalnızca gerçekten tamamlayana gider.

### Bilgi Yarışması

<img src="docs/images/bilgi.jpg" alt="Bilgi Yarışması" width="100%">

Soru herkesin ekranında aynı anda çıkar.

1. Host lobide soru sayısını (5 / 10 / 15 / 20) seçip yarışmayı başlatır.
2. Her soru için **20 saniye** var. Herkes 4 şıktan birini işaretler, cevap değiştirilemez.
3. Herkes cevaplayınca ya da süre bitince doğru cevap, kimin neyi seçtiği ve sıralama gösterilir.
4. Doğru cevap **500–1000 puan** getirir: ne kadar hızlıysan o kadar çok. Yanlış ya da boş: 0.

Sorular `games/sorular.txt` dosyasından gelir, [kendi sorularını ekleyebilirsin](#kendi-sorularını-ve-karakterlerini-ekle).

### OK mu NOK mu?

![OK mu NOK mu](docs/images/ok-nok.jpg)

Ekrana bir durum gelir: "Pizzaya ananas koymak", "Ayakkabıyla eve girmek"... Herkes gizlice damgasını basar: **OK** (olur) ya da **NOK** (olmaz).

1. Host lobide soru sayısını (5 / 10 / 15 / 20 / 30) seçip oyunu başlatır.
2. Her soru için **30 saniye** var. Oylama kapanana kadar fikrini değiştirebilirsin; kimin ne dediği o sırada görünmez.
3. Herkes oy verince ya da süre dolunca kimin ne dediği açılır. Çoğunlukla aynı fikirde olan **1 puan** alır, berabere kalırsa kimse almaz.
4. Oyun sonunda en uyumlu ikili, en zıt ikili ve çoğunluğa en çok ters düşen kişi açıklanır.

Sorular `games/ok_nok.txt` dosyasından gelir, [kendi sorularını ekleyebilirsin](#kendi-sorularını-ve-karakterlerini-ekle).

### Trust No One

![Trust No One](docs/images/trustnoone.jpg)

Bir tesisin kontrol odasındasınız. Oyunculardan biri gizlice **sabotajcı**, diğerleri **teknisyen**.

1. Her turda bir iş emri gelir. Herkes gizlice **YAP** ya da **PAS** seçer.
2. Sabotajcının bir de kapaklı **SABOTAJ** şalteri var: bir tıkla kapak açılır, ikinci tıkla sabote eder.
3. Görev yapılırsa sistem onarımı ilerler; sabotaj olursa geriler.
4. Her turdan sonra oylama: şüpheli birini ele ya da pas geç.

**Teknisyenler kazanır:** onarım %100'e ulaşırsa ya da sabotajcı elenirse.
**Sabotajcı kazanır:** ayakta 1 teknisyen kalırsa. En az 3 oyuncu gerekir.

### Kiss · Kill · Marry

![Kiss Kill Marry](docs/images/kkm.jpg)

Her turda 3 karakter çıkar (varsayılan liste Valorant ajanları). Birini **kiss**, birini **kill**, birini **marry** seç.
Başka oyuncularla aynı seçimi yaparsan puan alırsın: aynı kiss 1, aynı kill 1, aynı marry 2 puan.
İki seçimi yapınca üçüncüsü kendiliğinden dolar ve gönderilir.

Tur bitince "arka sayfa"da kimin neyi seçtiği görünür:

![KKM tur sonucu](docs/images/kkm-results.jpg)

Karakter listesi `games/character.txt` dosyasındadır, istediğin isimlerle değiştirebilirsin.

### Money Bags

![Money Bags](docs/images/money-bags.jpg)

Kapalıçarşı'da iki kişilik saklambaç. Odadaki ilk iki oyuncu oynar, roller her tur değişir.

1. **Saklayan** 10 keseden birine dokunarak parayı saklar. Seçim değişmez: para hep o numarada kalır. Bunun için **1 dakikası** vardır; bu sırada diğer ekranlar kararır.
2. Aynı sürede keseleri sürükleyip istediği yere taşır, **Sayıları karıştır** düğmesiyle numaraların yerini karıştırır. İşi erken biterse **Hazırım**'a basar. Süre dolduğunda kese seçmemişse para rastgele birine konur.
3. **Arayan**ın ekranı açılır ve keselere dokunarak parayı arar; boş keseler elenir. Paranın yeri tur bitene kadar yalnızca saklayanda görünür.

Arayan bulursa **10 akçe**, tek kese kalana kadar bulamazsa saklayan **5 akçe** alır.

---

## Kurulum

### Windows: hazır .exe (önerilen)

Python gerekmez.

1. [Releases](https://github.com/Tamerefe/K-LAN/releases/latest) sayfasından `K-LAN.exe`'yi indirip çift tıkla.
2. Windows Güvenlik Duvarı sorarsa **Özel ağlar**a izin ver (telefonların bağlanabilmesi için gerekli).

İstersen proje klasöründeki `build.bat`'a çift tıklayarak kendin de oluşturabilirsin (`dist\K-LAN.exe`).
Ayrıntılar: [build-tools/BUILD_INSTRUCTIONS.md](build-tools/BUILD_INSTRUCTIONS.md)

### Python ile (Windows, macOS, Linux)

Python 3.8 veya üstü gerekir. Tek bağımlılık `aiohttp`'dir.

```powershell
pip install -r requirements.txt
```

```powershell
python main.py
```

Windows'ta `K-LAN.bat`'a çift tıklamak da olur. `aiohttp` kurulu değilse kumanda bunu söyler ve tek tıkla kurmayı önerir.

Bir oyunu kumanda olmadan doğrudan da açabilirsin. Port vermek için `--port` kullan (varsayılan 8080):

```powershell
python games/tombala_game.py --port 9000
```

---

## Kumanda tuşları

<table>
<tr>
<td width="230"><img src="docs/images/panel.png" width="220" alt="Yayındaki kumanda"></td>
<td>

| Tuş | Ne yapar |
|---|---|
| **◀ ▶ ▲ ▼** | Oyun seçer (klavyede ok tuşları da olur) |
| **BAŞLAT / DURDUR** | Seçili oyunun sunucusunu açar ya da kapatır (klavyede Enter) |
| **Güç** (sağ üst) | Sunucuyu açar ya da kapatır |
| **QR KOD** | Katılma QR kodunu yeniden gösterir |
| **TARAYICI** | Oyunu bu bilgisayarın tarayıcısında açar |
| **PORT** | Portu değiştirir (sunucu kapalıyken) |
| **KOPYALA** | Katılma adresini panoya kopyalar |
| **YENİLE** | `games/` klasörünü yeniden tarar |
| **ÇIKIŞ** | Sunucuyu kapatıp kumandayı kapatır |

Ekranda yayın durumu, port, seçili oyun ve telefonların gireceği adres görünür.
Sunucu beklenmedik şekilde kapanırsa ekran bunu gösterir.

</td>
</tr>
</table>

---

## Host, lobi ve bağlantı kopması

**Host**

- Odaya ilk giren oyuncu host olur; köşedeki kutuda kimin host olduğu yazar.
- Oyunu başlatma, yeni tur ve Tombala'da pul çekme yalnızca host'tadır. Bu düğmeler diğerlerine gösterilmez, sunucu da yalnızca host'tan kabul eder.
- Host ayrılırsa sıradaki oyuncu host olur. Host, köşedeki listeden yetkiyi başkasına devredebilir.

**Bağlantı koparsa**

- Telefonun ekranı kilitlenirse, tarayıcı arka plana atılırsa ya da sayfa yenilenirse oyuncu **60 saniye** yerini korur.
- Sayfa sunucuya yeniden ulaşınca oyuncuyu aynı kişi olarak geri sokar: skoru, Tombala kartı, Trust No One rolü ve Money Bags'te sakladığı kese korunur.
- Kopan oyuncu host ise yetki geçici olarak sıradakine geçer, o dönünce geri alır.
- 60 saniyede dönmeyen oyuncu odadan çıkar. Süreyi `KLAN_RECONNECT_GRACE` ortam değişkeniyle (saniye) değiştirebilirsin.
- Oturum sekmeye özeldir: aynı bilgisayarda iki sekme açıp iki ayrı oyuncu olabilirsin.

---

## Kendi sorularını ve karakterlerini ekle

**Bilgi Yarışması**: `games/sorular.txt` dosyasına her satıra bir soru yaz. İlk cevap doğru olandır, oyunda şıklar karıştırılır. 2–4 cevap yazılabilir.

```
Türkiye'nin başkenti neresidir? | Ankara | İstanbul | İzmir | Bursa
```

Dosya her yeni yarışmada yeniden okunur, sunucuyu kapatmana gerek yok. Hatalı satırlar sunucu konsolunda uyarıyla atlanır.

**OK mu NOK mu?**: `games/ok_nok.txt` dosyasında her satıra bir durum yaz. Doğru cevabı olmayan, tartışma çıkaracak durumlar en iyisidir. Bu dosya da her yeni oyunda yeniden okunur.

**Kiss · Kill · Marry**: `games/character.txt` dosyasında her satıra bir isim yaz.

---

## Sorun giderme

**Telefon sayfayı açamıyor**

1. Telefon ve bilgisayar **aynı Wi-Fi'da** olmalı. Misafir ağları ve modemdeki "AP/istemci yalıtımı" ayarı cihazların birbirini görmesini engeller.
2. Windows Güvenlik Duvarı'nda **Özel ağlar**a izin ver. Ağın "Ortak" olarak işaretliyse telefonlar bağlanamaz.
3. Adresi QR yerine elle yazmayı dene (kumanda ekranında yazar, ör. `192.168.1.20:8080`).

**"Port kullanımda" hatası**
Başka bir program ya da açık kalmış eski bir sunucu aynı portu kullanıyor. Kumandadaki **PORT** tuşuyla başka bir sayı (ör. 8081) girip yeniden başlat.

**`No module named 'aiohttp'`**
Python ile çalıştırıyorsan `pip install -r requirements.txt` komutunu çalıştır. Kendi oluşturduğun `.exe` bu hatayı veriyorsa `build.bat`'ı `aiohttp` kurulu bir Python ile yeniden çalıştır; build scripti bunu artık kendisi kontrol eder.

---

## Yeni oyun eklemek

`games/` klasörüne `*_game.py` ile biten bir dosya koy, kumanda onu kendiliğinden listeler.
Oyunun adı sayfanın `<title>` etiketinden okunur.

<details>
<summary>Örnek şablon</summary>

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
#  - host'a ait düğmelere data-host-only, yalnızca misafirlerin göreceği metinlere data-guest-only
#  - isim kutusuna data-klan-name, katıl düğmesine data-klan-join ekleyin: sayfa yenilenince
#    ortak katman kayıtlı isimle bu düğmeye kendisi basar ve oyuncu aynı kişi olarak geri döner
INDEX_HTML = """<!doctype html>
<html><head><title>Yeni Oyun</title></head><body>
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

Ayrıntılar: [games/README.md](games/README.md) ve [lan/README.md](lan/README.md)

</details>

---

## Proje yapısı

<details>
<summary>Klasörler ve dosyalar</summary>

```
K-LAN/
├── main.py                    # Kumanda paneli (oyun seçici)
├── K-LAN.bat                  # Python ile hızlı başlatma
├── build.bat                  # .exe oluşturma
├── requirements.txt           # Bağımlılık: aiohttp
├── docs/images/               # README görselleri
├── build-tools/               # .exe oluşturma araçları
├── games/
│   ├── tombala_game.py
│   ├── bilgi_yarismasi_game.py
│   ├── ok_nok_game.py
│   ├── trustnoone_game.py
│   ├── kkm_game.py
│   ├── money_bags_game.py
│   ├── sorular.txt            # Bilgi Yarışması soruları
│   ├── ok_nok.txt             # OK mu NOK mu? soruları
│   └── character.txt          # KKM karakterleri
└── lan/
    ├── lan_server.py          # WebSocket sunucu, lobi, host, yeniden bağlanma
    └── qr.py                  # Bağımlılıksız QR kod üretici
```

</details>

---

## Katkı

Yeni oyun fikirleri ve düzeltmeler için pull request gönderebilirsin.

## Lisans

MIT. Ayrıntılar için [LICENSE](LICENSE) dosyasına bak.
