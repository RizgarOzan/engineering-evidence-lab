# Araştırma kaydı nasıl denetlenir?

## 1. Aynı sonucu yeniden üret

`python -B demo.py --out rerun` çalıştır. rerun/cli.jsonl içindeki iki record sonucunun kimliklerini karşılaştır. Aynı kimliğin çıkması için gözlemlerin sırası, kaynak dosyası ve ayarlar da aynı olmalı. Aynı kimlik deneyin gerçekten çalıştığını tek başına kanıtlar mı?

## 2. Sayıdan önce karşılaştırılabilirliği kontrol et

rerun/cases.json içindeki Changed unit ve Missing metric kayıtlarını aç. Değerler iyi görünse bile birim farklıysa veya bir ölçüm kayıpsa sayısal karşılaştırma yapılmıyor. İki deneyde de aynı alan silinirse ne olur? Ölçüt listesinin ayrı bir policy.json dosyasında tutulmasının nedenini açıkla.

## 3. Eşiği elle hesapla

Başlangıç hatası 1,5 birim. Mutlak tolerans 0,005, göreli tolerans yüzde 1. Toplam pay 0,020 olduğu için 1,520 geçer ve 1,521 sınırı aşar. Bu iki değer kontrollü hata enjeksiyonudur. Bir modelin başarımını göstermiyor. test_audit.py içinde sıfır ve negatif başlangıç değerleri için aynı kuralı incele.

## 4. Veri sızıntısını sınamayı genişlet

Yeni bir geçici dosyada eğitim örneğinin özelliklerini test kaydına kopyala. Kimliği ve hedef değeri farklı kalsa bile kayıt reddedilmeli. Tek bir özellik değiştirilince tam eşleşme denetimi artık yetmez. Aynı kişiden veya cihazdan gelen ölçümlerin ayrı bölümlere dağılmasını önlemek için gruplama anahtarını nasıl tasarlardın?

## 5. Kaynağın sınırlarını göster

README'deki record ve verify komutlarını çalıştır. Ardından kaynak dosyası olarak policy.json ver. Çıkış kodu 3 olmalı. Geçerli bir özetin, üretici kimliğine veya bildirilen değerin doğruluğuna kefil olmadığını açıkla. Üretim öncesi sürüm, bağımlılıklar, cihaz bilgisi ve erişim izinleri için hangi ek kanıtların gerektiğini listele.
