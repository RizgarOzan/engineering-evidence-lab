# DataForge çalışma rehberi

Bu örneği incelerken amaç, bir kesintiden sonra hangi satırın neden kaldığını kendi başına açıklayabilmek. Deney sentetik verilerle SQLite üzerinde çalıştı. Adayın önceki profesyonel deneyimi veya üretim trafiği hakkında kanıt sunmaz.

## Beş dakikalık prova

1. README'deki ilk dört komutu temiz bir veritabanında çalıştır. İlk satırdaki sürüm 2, daha eski bir zaman damgası taşıyor. Hangi kayıt güncel olmalı? Kaynağın verdiği sürüm numarası neden daha güvenilir olabilir?
2. Örneğin ilk iki satırını ayrı bir dosyaya al. Bu dosyayı boş bir veritabanına yükle. 3 ve 1 geldiğinde en büyük ofset 3, kesintisiz işlenen son ofset 1 olmalı. Aynı veritabanına üçüncü satırı eklediğinde kontrol noktası 3'e ilerler.
3. Dokuz satırın tümünü iki kez yükle. Kaynak ve ofset aynıysa ham metni karşılaştır. Ofset farklıysa aynı olayın aynı sürümündeki alanları karşılaştır. Bir tekrarın kayda girdiği, diğerinin yalnızca çalışma sayacına eklendiği yeri record fonksiyonunda bul.
4. Sadece kesinti testini çalıştır. İşlem commit öncesinde 53 koduyla kapanır. Yeniden açılan bağlantıda neden yalnızca önceki paket kalıyor? Commit sonrasında üreticiye onay ulaşmadan süreç kapanırsa tekrar yükleme hangi kuralla güvenli kalır?
5. Rapordaki SQL planlarını incele. İndeks neden hem filtreyi hem toplamı karşılıyor? Her yazmada fazladan bir indeks tutulmasının maliyetini nasıl ölçerdin?

```sh
head -n 2 sample.jsonl > gap.jsonl
sed -n '3p' sample.jsonl > fill.jsonl
python -B dataforge.py gap.sqlite ingest gap.jsonl
python -B dataforge.py gap.sqlite check
python -B dataforge.py gap.sqlite ingest fill.jsonl
python -B dataforge.py gap.sqlite check
python -B -m unittest -v test_dataforge.Pipeline.test_subprocess_death_after_checkpoint_before_commit
```

## Kendi değişikliğinle doğrula

- Geçersiz konum 5 için düzeltilmiş içeriği aynı konumda gönder. Önceki karantina kaydı korunur. Ardından yeni bir konumda gönder ve beklenen sonucu bir teste bağla.
- Bir olayın iki çelişkili sürümünü ters sırada işle. İlk gelen kazanır kuralının zayıf yönünü açıkla. Kaynak sırasına göre karar vermek gerekirse hangi durumları yeniden hesaplamak gerekir?
- Yeni bir dizinde aynı deneyi üret. Sayımların eşleşmesini bekle. Sorgu sürelerini birebir yeniden üretmen gerekmez. Farkların olası nedenlerini kaydet.

## Rol ve devam sırası

MixRank ve benzeri veri ekipleri için öne çıkan kanıtlar dosya işleme, SQL ile uyuşmazlık bulma ve tekrar yükleme testleri. PostgreSQL, dbt veya orkestrasyon deneyimi bu örnekten çıkarılamaz. Adayın kendisi kodu inceleyip çalıştırmadan ve yaptığı değişiklikleri açıklamadan kişisel beceri iddiasına çevrilmemeli.

P3 SignalLens için ajan değerlendirmesi ve izlenebilirlik kanıtını, P4 QueueFoundry için Go kuyruklarında işçi kesintisini incele. P5'te mevcut Telco Billing projesinin tekrar ödeme testlerini genişlet. Açık roller gerektirirse P6 Qt/CMake, P7 belge modeli değerlendirmesi ve P8 yerel performans deneylerine geç.
