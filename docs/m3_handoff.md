# M3 devir notu: Cagatay -> Egemen

> Arsivlenmis ara asama devir notu. Egemen'e ayrilan bolum de tamamlandi;
> guncel durum README ve docs/cleaning_report.md icindedir. Asagidaki is bolumu
> ilk devir anini anlatir. M3 teslim referansi: `m3`.

Bu devirde Cagatay'in olcum profili, temizleme kurallari, tablo semalari ve rapor 1-5
bolumleri teslim edildi; ardindan Egemen'in bolumu de tamamlandi.
Veri mevcut M1 arsivinden geldi; API tekrar cagrilmadi.

## Calistirma

```bash
git pull --rebase
python src/load.py
python notebooks/profile_quick.py
python src/clean.py
python notebooks/check_m3_safety.py
```

Notebook: `notebooks/m3_profile.ipynb`; ciktilari kayitli, M2 DB uzerinde bastan sona
calisir. Jupyter arayuzu kullaniliyorsa kendi Python ortamini kernel olarak sec.
Kodun kendisi ek Python kutuphanesi gerektirmez. Notebook M2'ye veya clean tablolara yazmaz.

## Tamamlanan entegrasyon

Cagatay'in olcum tablolari ile Egemen'in kategori ve esleme tablolari ayni temizleme transaction'inda birlestirildi. Temizlenen alti tablo, esleme kararlari, dogrulama sonuclari ve veri sinirlari [M3 raporunda](cleaning_report.md) kayitlidir.

## Tamamlanan kanitlar ve sinirlar

- Ham dosyalardan yeniden uretilen M2 mevcut DB ile yedi tabloda ayni.
- Iki olcum clean tablosunun tum anahtar ve raw degerleri kaynakla ayni.
- M2 hashleri clean oncesi/sonrasi ayni; ilk kurulum ve yeniden kurulumda yarida hata
  tum transaction'i geri aliyor, ilk kurulum DDL'i de geri aliniyor.
- IQR katsayisi 3 -> 4 -> 3: sadece IQR bayraklari degisiyor, eski icerik geri geliyor.
- Gecersiz ISO hafta, gelecek dolu gozlem ve has_reported celiskisi sentetik kayitlarla
  kontrol edildi. Eksik hafta tekrar serisini kiriyor; sifir bit sayisi ariza sayilmiyor.
- Bayrak onceligi ve esik duyarliligi raporda. 196.18 C temizde NULL; 34.29 C korunuyor.
- Eksikligin gercek nedeni, tedavi yoklugunun anlami ve kimlik gecmisi kesinlesmedi.
- `docs/evidence/m3_measurements_*` dosyalari **ara asama** kanitlari; nihai teslim
  ciktisi diye kullanma. `m3_measurement_safety.json` M2 ve olcum hashlerini kaydeder.
