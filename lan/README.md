# LAN Sunucusu

Bu klasör, tüm oyunların kullanabileceği temel LAN sunucu altyapısını içerir.

## İçindekiler

- `lan_server.py` - WebSocket tabanlı temel sunucu

## Kullanım

Oyun dosyalarınızda bu modülü import edin:

```python
from lan.lan_server import create_app, run_server, broadcast, build_payload
```

## Özellikler

- WebSocket bağlantı yönetimi
- Oyuncu kayıt/çıkış işlemleri
- Mesaj yayınlama (broadcast)
- Oyun durumu senkronizasyonu
- Host / lobi sistemi: ilk katılan host olur, `HOST_ONLY_MESSAGES` yalnızca host'tan kabul edilir
- Yeniden bağlanma: kopan oyuncu `KLAN_RECONNECT_GRACE` saniye (varsayılan 60) yerini korur,
  sayfa gizli anahtarla (`resume`) aynı oyuncu olarak geri döner
- Her sayfaya otomatik eklenen ortak katman: host göstergesi, `data-host-only` / `data-guest-only`,
  `data-klan-name` + `data-klan-join` ile otomatik geri katılma

## Oyunların bağlanabileceği noktalar

| Ad | Ne zaman |
|----|----------|
| `handle_game_message(ws, data)` | Oyuna ait her mesajda |
| `send_state()` | Durum yayınlanırken (oyun kendi durumunu ekler) |
| `on_player_joined(ws, pid)` | Oyuncu katıldığında **veya kopup geri döndüğünde** |
| `on_player_left(pid)` | Oyuncu odadan tamamen çıktığında (bekleme süresi dolunca) |
| `HOST_ONLY_MESSAGES` | Yalnızca host'un gönderebileceği mesaj tipleri |
| `is_online(pid)` | Oyuncunun bağlantısı şu an açık mı |
