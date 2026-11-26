# WinAjan — Windows 10/11 Teknik Servis Yapay Zekâ Ajanı

Bir teknik servis uzmanı gibi çalışan; **Servisleri**, **Kayıt Defterini (Registry)**, **Sürücüleri (Drivers)**, **Hata Kodlarını / Olay Günlüklerini**, **Windows Klasörünü** ve **Kurulu Programları** adım adım kullanıcı izni ve yönetici yetkisiyle inceleyip onaran taşınabilir masaüstü yapay zekâ ajanı.

<img src="screenshots/01.jpg" alt="" width="200">
<img src="screenshots/02.jpg" alt="" width="200">
<img src="screenshots/03.jpg" alt="" width="200">
<img src="screenshots/04.jpg" alt="" width="200">

## Öne Çıkan Özellikler
- **Sıfır Ek Bağımlılık**: Yalnızca Python standart kütüphanesi (`tkinter`, `http.client`, `ctypes`, `subprocess`) kullanır.
- **Gemini + Groq Çift Sağlayıcı & Ayrı Model Seçici**: Sağlayıcı seçildiğinde canlı model listesi ayrı pencerede açılır; hata/kota durumunda tek tıkla diğer sağlayıcıya geçilebilir.
- **Adım Adım İzin & Risk Kalkanı**:
  - Salt-okunur teşhis komutları (servis, reg, driver, olay günlüğü, dizin tarama) kullanıcı onayıyla çalışır.
  - Değişiklik yapan/yetkili komutlar `⚠ RİSKLİ / YETKİLİ KOMUT` uyarısı ve `Riski Kabul Ediyorum` onayı ister.
  - Kayıt defteri değişikliklerinden önce `backups/` klasörüne otomatik `.reg` yedeği alınır.
- **Yönetici Yetkisi (UAC)**: Eksik yetkide tek tıkla `Yönetici İzni Al` veya `--uac-admin` ile derleme.
- **Taşınabilir & Yazma Korumalı USB Desteği**:
  - Bellek yazılabilirse `win_ajan_log.txt`, `win_ajan_keys.json` ve `backups/` `.exe` ile aynı dizinde tutulur.
  - Fiziksel yazma korumalı (salt-okunur) USB bellek algılanırsa müşteri PC masaüstünü kirletmemek için loglar ve yedekler otomatik olarak `%TEMP%\WinAjan\` klasörüne yazılır (USB'deki hazır `win_ajan_keys.json` yine okunur).
  - Üst çubuktaki **Loglar** butonuyla oturum kayıtları doğrudan görüntülenebilir, klasör açılabilir veya tek tıkla **Masaüstüne Kaydet** ile dışa aktarılabilir.

## API Anahtarları Nasıl Çalışır?
- GitHub güvenliği için gerçek anahtarlar repoya eklenmez (`win_ajan_keys.json` `.gitignore` içindedir).
- Program ilk kez açıldığında `win_ajan_keys.json` dosyasını otomatik oluşturur ve kullanıcıdan arayüz üzerinden (veya **Ayarlar** menüsünden) kendi API anahtarını girmesini ister.
- İsteğe bağlı olarak kullanıcılar `win_ajan_keys.example.json` dosyasını `win_ajan_keys.json` adıyla kopyalayıp anahtarlarını doğrudan dosyaya da yazabilir.

## Çalıştırma ve Tek EXE Derleme
```bash
python win_ajan_gui.py
```
Tek `.exe` üretmek için `build_exe.bat` dosyasını çalıştırın (`dist\win_ajan.exe`).
