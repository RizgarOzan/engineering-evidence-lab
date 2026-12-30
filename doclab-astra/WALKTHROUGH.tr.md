# DocLab mülakat provası

1. Önce evidence/scans/heldout-00-faded.png dosyasını aç. Toplamın ilk rakamı silik. Alt toplam 112,52 ve vergi 9,00. Eksik rakamı doğrulamak için hangi ikinci kaynağı istersin?
2. Aynı dosyayı extract.py ile işle. OCR toplamı 21,52 ve güven puanı 95,57. extract.py içindeki Fields.balanced fonksiyonunu bul. Bu kontrol olmasa neden eşik tek başına yetersiz kalırdı?
3. evidence/report.html sayfasında ilk kaydı aç. Aynı belgenin temiz sürümü heldout-00-clean.png ile karşılaştır. Toplamı 121.52 olarak düzelt, gerekçe yaz ve JSON dosyasını dışa aktar. README'deki review.py komutuyla ayrı bir sonuç üret. İlk ölçüm neden değişmemeli?
4. Eğimli görüntülerde 20, yan dönenlerde 60 alan geri kazanıldı. Telefon fotoğrafı saat yönünde dönerse sabit yön varsayımı ne yapar? Yeni bir testte ters dönüş ekle. İki yönün OCR sonuçlarını karşılaştırmanın gecikme maliyetini ölç.
5. Aynı fişin dört türevi neden bağımsız dört örnek sayılmaz? Yeni bir düzen ve başka bir yazı tipini ayırarak ikinci bir test kümesi oluştur. Mevcut sonuçlara bakarak yaptığın değişikliği yeni veriyle sınamadan genelleme yapma.

Bu çalışma önceden eğitilmiş Tesseract ile sentetik değerlendirme örneğidir. Model eğitimi, üretim trafiği veya ticari doğruluk iddiası taşımaz.
