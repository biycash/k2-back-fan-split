# K2 Pro arka fan ayrımı: filtrelenmesi gereken hava gerçekten filtreden geçsin

[English](README.md) · **Türkçe**

> ⚠️ **Hangi yazıcılar?** Sorun yalnızca bir **Creality K2 Pro** üzerinde bulundu, çözüm de onun için yapıldı ve
> onda test edildi. **K2** ve **K2 Plus**'ta da aynı sorunun olması çok muhtemel, ama **bunu doğrulayamadık**.
> Çözümün onlarda da çalışacağını umuyoruz, ama **deneme şansımız olmadı**.
> Kurulum aracı önce yazıcının ayarlarını kontrol ediyor; farklıysa hiçbir şey değiştirmeden duruyor. K2 ya da K2 Plus'ta
> denerseniz, çalışsın çalışmasın sonucu lütfen bir [issue](https://github.com/biycash/k2-back-fan-split/issues) ile
> bildirin.

Creality K2 Pro'nun **arkasında iki egzoz fanı** var: biri havayı **filtreden** geçirerek, diğeri **doğrudan** dışarı atıyor.
Stok yazılımda ikisi **tek bir yazılım kanalına** bağlı, yani hep birlikte çalışıyorlar. Back fan her döndüğünde
hazne havasının (ABS/ASA dumanı dahil) bir kısmı **filtreden geçmeden** odaya çıkıyor.

Bu küçük Klipper eklentisi iki fanı ayırıyor:

| Baskıda kullanılan... | Filtreli fan | Filtresiz fan |
|---|---|---|
| Creality Print'te **"Aktif hava filtreleme"** işaretli en az bir filament | çalışır | **kapalı kalır** |
| böyle bir filament yoksa (ör. PLA, PETG, TPU) | çalışır | çalışır (stok davranış) |

Seçim her baskı başında ve devam ettirmede otomatik yapılır. Yazıcıda başka bir şey yapmanız gerekmez.

> **K2 Pro** üzerinde test edildi (Aralık 2026 firmware). K2 ve K2 Plus'ta test edilmedi (en üstteki nota bakın).
> Her durumda bir kere pin testi yapın (aşağıda).

---

## Sorun

K2 Pro'nun stok `printer.cfg` dosyası:

```ini
[multi_pin chassis_fan]
pins: PB1,PB3          # PB1 = filtreli fan, PB3 = filtresiz fan (pin testiyle doğrulandı)
[output_pin fan1]      # ekrandaki "Back fan", slicer'dan M106 P1
pin: multi_pin:chassis_fan

[multi_pin filter_fan]
pins: PB1,PB3
[temperature_fan chamber_fan]   # M141/M191 ile 40 °C ve altında hazne termostatı
pin: multi_pin:filter_fan
```

Hem **back fan** (M106 P1) hem **hazne termostatı** PB1 ve PB3'ü aynı anda ve aynı hızda sürüyor.

**Sonuçları**

- ABS/ASA/PC/naylon basarken Creality Print egzozu açtığında ("Aktif hava filtreleme": baskı sırasında ve sonunda
  `M106 P1 S…`), **filtresiz fan da çalışıyor**. Bu fanın attığı hava filtreden geçmiyor.
- Filtresiz yolda filtre direnci olmadığı için bu fan muhtemelen filtreli fandan **daha fazla** hava atıyor. Dışarı
  atılan dumanın (stiren, uçucu organik bileşikler, ince partiküller) büyük ihtimalle yarıdan fazlası doğrudan odaya
  gidiyor.
- Filtre kartuşu beklediğinizden çok daha az iş görüyor.

## Nasıl çalışıyor (basitçe)

1. Creality Print her G-code dosyasının sonuna bir özet yazar, örneğin:
   ```
   ; filament used [mm] = 0.00, 1449.73, 33.10
   ; activate_air_filtration = 0,1,0
   ```
2. Baskı **başlarken veya devam ettirilirken** eklenti bu iki satırı okur. Sadece **gerçekten kullanılan** (miktarı > 0)
   filamentler sayılır. Projede duran ama basılmayan filamentler hesaba katılmaz.
3. Kullanılan filamentlerden **herhangi birinde** hava filtreleme işaretliyse mod **filtered** olur: filtresiz fan 0'da
   tutulur, filtreli fan istenen hızda döner. Değilse mod **both** olur (stok).
4. Mod **baskı bitince de devam eder**. Böylece ABS baskısından sonraki egzoz da filtreden geçer. Mod ancak bir sonraki
   baskı başlayınca değişir ve yeniden başlatmada korunur.

Aynı kural hazne termostatı (M141 ile 40 °C ve altı) için de geçerli. Filtreli baskıda termostat sadece filtreli fanı
kullanır.

Fluidd/Mainsail konsolu her baskı başında kararı gösterir:
```
back_fan_split: mode filtered (auto: Parca_ABS_2h.gcode - used filaments [2], air filtration on: [2])
back_fan_split: mode both (auto: Braket_PLA_1h.gcode - used filaments [3], air filtration on: none)
```

## Slicer ayarı (Creality Print / OrcaSlicer)

Filtrelenmesi gereken malzemelerin (ABS, ASA, PC, PA …) **filament ayarlarında** **"Aktif hava filtreleme"**
(Activate air filtration) seçeneğini işaretleyin. Seçenek soğutma bölümünde, egzoz fanı ayarlarının yanındadır. İki
egzoz hızını da ("baskı sırasında" / "baskı sonunda") ayarlayın. PLA/PETG/TPU'da kapalı bırakın.

Hepsi bu. Eklenti aynı ayarı kullanıyor, yani "hava filtreleme" artık "**sadece** filtreli çıkışı kullan" anlamına da
geliyor.

## Kurulum (Windows, kolay yol)

Gerekenler:
- **Root erişimi:** yazıcı ekranında **Ayarlar → Root account information**, kutuyu işaretleyin, yaklaşık 30 saniye
  bekleyin, OK'e basın. Root parolası orada görünür.
- Yazıcının **IP adresi** (Ayarlar → Ağ).
- Yazıcı **boşta** olmalı (baskı yapmıyor). Kurulum Klipper'ı yeniden başlatır (FIRMWARE_RESTART).

Adımlar:
1. Bu depoyu indirin (**Code → Download ZIP**) ve zip'i açın.
2. **`Install-BackFanSplit.cmd`** dosyasına çift tıklayın.
   - Windows "Windows bilgisayarınızı korudu" derse: **Ek bilgi → Yine de çalıştır**.
   - İlk çalıştırmada **Posh-SSH** modülünün yüklenmesi için `E` yazın (SSH için gerekli).
   - IP adresini ve root parolasını girin. Parola yazarken görünmez, bu normal. Hiçbir yere kaydedilmez.
3. Kurulum aracı:
   - `printer.cfg` içinde beklenen `[multi_pin chassis_fan]` / `[multi_pin filter_fan]` bölümlerini kontrol eder;
     farklıysa **hiçbir şey değiştirmeden durur**;
   - `back_fan_split.py` dosyasını `/usr/share/klipper/klippy/extras/` klasörüne kopyalar ve md5 ile doğrular;
   - `/mnt/UDISK/printer_data/config/back_fan_split.cfg` dosyasını yazar;
   - yedek aldıktan sonra (`printer.cfg.bak_<tarih>_bfsplit`) `printer.cfg` dosyasına `[include back_fan_split.cfg]`
     satırını ekler;
   - Klipper'ı yeniden başlatır ve durumu gösterir;
   - **pin testi** yapmayı önerir.

Diğer dosyalar:
- `Check-BackFanSplit.cmd` durumu gösterir, hiçbir şey değiştirmez.
- `PinTest-BackFanSplit.cmd` pin testini tekrar yapar.
- `Uninstall-BackFanSplit.cmd` her şeyi kaldırır; iki fan yine birlikte çalışır.

### Pin testi (bir kere yapın)

Test modu FILTERED yapar ve back fanı %100 çalıştırır. Yazıcının arkasına bakın: hava **sadece filtreli çıkıştan**
gelmeli. Diğerinden geliyorsa sizin yazıcınızda pinler ters demektir. Şununla yeniden kurun:

```
Install-BackFanSplit.cmd -UnfilteredPin PB1
```

Konsoldan elle pin testi: `BACK_FAN_MODE MODE=FILTERED`, sonra `SET_PIN PIN=fan1 VALUE=255`, bakın, sonra
`SET_PIN PIN=fan1 VALUE=0` ve `BACK_FAN_MODE MODE=BOTH`.

## Elle kurulum (Linux / macOS / herhangi bir SSH istemcisi)

```sh
# depo klasöründen, yazıcı boştayken
scp extras/back_fan_split.py root@YAZICI_IP:/usr/share/klipper/klippy/extras/
scp config/back_fan_split.cfg root@YAZICI_IP:/mnt/UDISK/printer_data/config/
ssh root@YAZICI_IP
cd /mnt/UDISK/printer_data/config
cp -p printer.cfg printer.cfg.bak_bfsplit
sed -i '/^\[include motor_control.cfg\]/a [include back_fan_split.cfg]' printer.cfg
grep -n 'back_fan_split' printer.cfg      # tam olarak bir include satırı görünmeli
```
Sonra konsoldan `FIRMWARE_RESTART` gönderin ve `BACK_FAN_STATUS` ile kontrol edin. `printer.cfg` dosyanızda
`[include motor_control.cfg]` satırı yoksa `[include back_fan_split.cfg]` satırını `#*# SAVE_CONFIG` bloğunun
**üstünde** herhangi bir yere koyun.

## Konsol komutları

| Komut | Ne yapar |
|---|---|
| `BACK_FAN_STATUS` | Durumu gösterir. Beklenen: `patched=True print_start_hook=True … unfiltered_pin=PB3` |
| `BACK_FAN_MODE MODE=FILTERED` | Filtresiz fanı hemen kapatır. Bir sonraki baskı başına ya da devam ettirmeye kadar geçerli. |
| `BACK_FAN_MODE MODE=BOTH` | Hemen stok davranışa döner. Bir sonraki baskı başına ya da devam ettirmeye kadar geçerli. |
| `BACK_FAN_MODE MODE=AUTO` | Mevcut (ya da son) baskı dosyasına göre yeniden karar verir. |

## Firmware güncellemesinden sonra ⚠️

Creality firmware güncellemeleri Klipper klasörünü değiştirebilir. O zaman:
- `back_fan_split.py` silinmiş ama `printer.cfg` içinde `[include back_fan_split.cfg]` duruyorsa **Klipper açılmaz**
  ("Section 'back_fan_split' is not a valid config section"). `Install-BackFanSplit.cmd` dosyasını tekrar çalıştırın,
  dosyayı geri koyar. Ya da include satırını silin.
- Include satırı ya da .cfg dosyası silinmişse eklenti sadece devre dışı kalır (iki fan birlikte).
  `Check-BackFanSplit.cmd` ile bakıp yeniden kurun.
- Her güncellemeden sonra `BACK_FAN_STATUS` çıktısında `patched=True print_start_hook=True` görünmeli. Görünmüyorsa
  Creality `multi_pin.py` ya da `print_stats.py` dosyasını değiştirmiş demektir. `klippy.log` içinde `back_fan_split:`
  uyarılarına bakın.

## Bilmekte fayda var

- **Creality dosyalarına dokunulmaz.** Eklenti mevcut iki `multi_pin` nesnesini çalışma sırasında sarmalar. Stok
  bölümler olduğu gibi kalır; include satırını silince stok davranış geri gelir.
- **Filtreli modda hava akışı daha az.** Tek fan egzoz yaptığı için hazne biraz daha sıcak kalır. ABS/ASA'da bu
  genelde istenen bir şeydir.
- **Fan hatası yok.** K2 Pro'da fan devir takibi (`fan_feedback`) arka fanları değil, hazne ısıtıcısının fanlarını
  izliyor. Bu yüzden filtresiz fanı 0'da tutmak hata vermez. Sizin modelinizde fan hatası alırsanız kaldırın ve bir
  issue açın.
- **Özet satırları olmayan dosyalar** (başka slicer'lar, çok eski dosyalar) **both** modunda basılır.
- **Zamanlama güvenliği.** Her MCU pininin kendi komut kuyruğu var. Eklenti ek komutlarını o pinin önceki komutundan
  en az 0,1 s sonraya koyar, böylece komutlar sırayı bozmaz. Sıra bozulsaydı yazıcı MCU hatasıyla dururdu.
- **Durum dosyası:** `/mnt/UDISK/printer_data/back_fan_split_state.json`.

## Çevrimdışı test

`tests/back_fan_split_test.py` yazıcının **gerçek** `multi_pin.py` dosyasını sahte MCU pinleriyle yükler. Mod
mantığını, pin değerlerini, komut sırasını ve yazıcıdaki son 15 G-code dosyasını kontrol eder. Ayrı bir Python
işleminde çalışır, çalışan Klipper'a dokunmaz:

```sh
mkdir -p /tmp/bfst
# extras/back_fan_split.py ve tests/back_fan_split_test.py dosyalarını /tmp/bfst içine kopyalayın
python3 /tmp/bfst/back_fan_split_test.py     # son satır: RESULT PASS
rm -rf /tmp/bfst
```

## İletişim

Sorular, K2 / K2 Plus'ta deneme sonuçları ya da sorunlar için bir [issue](https://github.com/biycash/k2-back-fan-split/issues)
açın veya **akyay.enes@gmail.com** adresine yazın.

## Sorumluluk reddi

Bu bir topluluk projesidir. Creality tarafından yapılmamıştır ve desteklenmez. Yazıcınızın firmware ayarlarını
kendi sorumluluğunuzda değiştirirsiniz. Kurulum aracı `printer.cfg` dosyasının yedeğini alır; kaldırma aracı stok
davranışı geri getirir.

## Lisans

GPL-3.0, Klipper ile aynı lisans. Bkz. [LICENSE](LICENSE).
