#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Windows Teknik Servis Yapay Zekâ Ajanı - Masaüstü Arayüzü (Gemini + Groq Yedekli)
---------------------------------------------------------------------------------
- Sadece Python standart kütüphanesi (tkinter, http.client, ctypes, subprocess) kullanır;
  ek paket kurulumu gerekmez.
- İstenirse PyInstaller ile tek dosya .exe olarak derlenebilir (USB flash bellekte taşınabilir):
    pip install pyinstaller
    pyinstaller --onefile --noconsole --uac-admin --name win_ajan win_ajan_gui.py
"""

import ctypes
import http.client
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import scrolledtext
import urllib.parse
from datetime import datetime

# ==========================================================
# UYGULAMA DİZİNİ, YAZMA KORUMASI VE TAŞINABİLİR YOLLAR
# ==========================================================

UYGULAMA_DIZINI = (
    os.path.dirname(os.path.abspath(sys.executable))
    if getattr(sys, "frozen", False)
    else os.path.dirname(os.path.abspath(__file__))
)


def dizin_yazilabilir_mi(dizin):
    """Fiziksel yazma korumalı USB veya salt-okunur klasörleri test dosyasıyla algılar."""
    try:
        with tempfile.NamedTemporaryFile(dir=dizin, prefix=".wajan_test_", delete=True):
            return True
    except OSError:
        return False


YAZMA_KORUMALI = not dizin_yazilabilir_mi(UYGULAMA_DIZINI)
if YAZMA_KORUMALI:
    _temp_aday = os.path.join(tempfile.gettempdir(), "WinAjan")
    try:
        os.makedirs(_temp_aday, exist_ok=True)
        YAZILABILIR_DIZIN = _temp_aday
    except OSError:
        YAZILABILIR_DIZIN = os.path.join(os.path.expanduser("~"), "WinAjan")
        os.makedirs(YAZILABILIR_DIZIN, exist_ok=True)
else:
    YAZILABILIR_DIZIN = UYGULAMA_DIZINI

LOG_DOSYASI = os.path.join(YAZILABILIR_DIZIN, "win_ajan_log.txt")
YEDEK_DIZINI = os.path.join(YAZILABILIR_DIZIN, "backups")
USB_ANAHTAR_DOSYASI = os.path.join(UYGULAMA_DIZINI, "win_ajan_keys.json")
ANAHTAR_DOSYASI = os.path.join(YAZILABILIR_DIZIN, "win_ajan_keys.json")
ENV_DOSYASI = os.path.join(UYGULAMA_DIZINI, ".env")
TEMP_ENV_DOSYASI = os.path.join(YAZILABILIR_DIZIN, ".env")

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

SAGLAYICI_MODELLERI = {
    "gemini": os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"),
    "groq": os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
}
DOGRULANAN_SAGLAYICILAR = set()
AKTIF_SAGLAYICI = "gemini" if GEMINI_API_KEY else "groq"

GROQ_SOHBET_DISI = (
    "whisper", "tts", "playai", "orpheus", "guard", "safeguard", "embed"
)
GROQ_TERCIH_SIRASI = [
    "openai/gpt-oss-120b",
    "llama-3.3-70b-versatile",
    "meta-llama/llama-4-maverick-17b-128e-instruct",
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "qwen/qwen3-32b",
    "moonshotai/kimi-k2-instruct",
    "openai/gpt-oss-20b",
    "llama-3.1-8b-instant",
]

GEMINI_SOHBET_DISI = (
    "embedding", "imagen", "veo", "tts", "aqa", "robotics",
    "computer-use", "deep-research", "native-audio", "live",
)
GEMINI_TERCIH_SIRASI = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.5-pro",
    "gemini-flash-latest",
]

API_BEKLEME_LIMITI = 60   # saniye
KOMUT_TIMEOUT = 90        # saniye
MODELE_GIDEN_MAX = 3500
EKRANA_MAX = 8000
SON_MESAJ_SAYISI = 12
ARDISIK_RED_LIMITI = 3

SISTEM_TALIMATI = r"""
Sen uzman bir Windows 10/11 Teknik Servis ve Sistem Mühendisi ajanısın.
Kullanıcının Windows bilgisayarındaki sorunu çözmek için Yönetici yetkisi ve
kullanıcının adım adım açık izni ile çalışıyorsun.

İnceleyebileceğin alanlar (her komut kullanıcı onayından geçer):
- Windows Servisleri (Get-Service, sc query, sc qc, Get-CimInstance Win32_Service)
- Kayıt Defteri (reg query, Get-ItemProperty, HKLM/HKCU, Uninstall kayıtları)
- Sürücüler / Aygıt Yöneticisi (pnputil /enum-drivers, driverquery /v, Get-PnpDevice)
- Olay Günlükleri & Hata Kodları (Get-WinEvent -LogName System/Application, wevtutil, C:\Windows\Minidump)
- Windows Klasörü & Sistem Dosyaları (C:\Windows, System32, Logs\CBS\CBS.log, sfc /verifyonly, DISM)
- Kurulu Programlar & Dizinler (Program Files, ProgramData, AppData, Get-Package)

YANIT FORMATI (her yanıtta bunlardan yalnızca biri):

  NEDEN: <Türkçe 1-2 kısa cümle: bu komutu neden çalıştırıyorsun, neyi kontrol etmeyi/çözmeyi hedefliyorsun>
  KOMUT: <tek satır PowerShell veya CMD komutu>

veya sorun gerçekten çözüldüyse:

  TAMAMLANDI: <ne yaptığının kısa özeti ve kullanıcıdan sistemi kontrol etmesi isteği>

KURALLAR:
1. Her yanıtta yalnızca BİR komut üret. KOMUT ve TAMAMLANDI'yı ASLA aynı yanıtta kullanma.
2. Komut tek satır olmalı, "KOMUT: " ile başlamalı ve doğrudan PowerShell içinde çalışabilmeli.
3. Önce salt-okunur teşhis komutlarıyla kök nedeni bul, sonra gerekiyorsa düzeltme/onarım öner.
4. Bir komutun başarılı olduğunu çıktıyı görmeden varsayma. Çıktıyı yorumla.
5. Sadece bilgi okumak sorunu çözmüş sayılmaz. Kullanıcı doğrulamadan TAMAMLANDI yazma.
6. Kullanıcı "düzelmedi" derse önceki yöntemi tekrarlama, FARKLI bir teşhis/onarım yöntemi dene.
7. Disk biçimlendirme, kullanıcı dosyalarını toplu silme gibi geri döndürülemez yıkıcı işlemler önerme.
8. Sorunu çözmek için yetkili işlem gerekiyorsa (sc config, net start/stop, Restart-Service, reg add, pnputil /delete-driver, sfc /scannow, DISM /Online /Cleanup-Image /RestoreHealth, takeown, icacls, Remove-Item vb.) bu komutları ÖNERMEKTEN ÇEKİNME. Program riskli komutları kullanıcıya uyarıyla gösterir ve "Riski kabul ediyorum" onayı aldıktan sonra çalıştırır.
9. Uzun çıktıları sınırlamak için Select-Object -First 40, -MaxEvents 25 veya Where-Object kullan.
10. Komut çalıştırılmazsa veya kullanıcı iptal ederse nedenini okuyup farklı bir yöntemle devam et.
""".strip()


# ==========================================================
# YARDIMCILAR, YÖNETİCİ YETKİSİ & YEREL ANAHTAR DEPOLAMA
# ==========================================================

def log_yaz(baslik, metin=""):
    """Oturum kaydını yazılabilir dizindeki (USB veya %TEMP%\\WinAjan) win_ajan_log.txt dosyasına ekler."""
    try:
        os.makedirs(YAZILABILIR_DIZIN, exist_ok=True)
        zaman = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(LOG_DOSYASI, "a", encoding="utf-8") as f:
            f.write(f"[{zaman}] {baslik}\n")
            if metin:
                f.write(str(metin).rstrip() + "\n")
            f.write("-" * 44 + "\n")
    except OSError:
        pass


def yonetici_mi():
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def yonetici_olarak_yeniden_baslat():
    """Uygulamayı UAC yönetici yetkisiyle yeniden başlatır."""
    if sys.platform != "win32":
        return False
    try:
        if getattr(sys, "frozen", False):
            hedef = sys.executable
            params = " ".join(f'"{a}"' for a in sys.argv[1:])
        else:
            hedef = sys.executable
            params = " ".join(f'"{a}"' for a in [os.path.abspath(__file__)] + sys.argv[1:])
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", hedef, params, UYGULAMA_DIZINI, 1)
        return rc > 32
    except Exception:
        return False


def saglayici_adi(saglayici):
    return "Google Gemini" if saglayici == "gemini" else "Groq"


def saglayici_anahtari(saglayici):
    return GEMINI_API_KEY if saglayici == "gemini" else GROQ_API_KEY


def diger_saglayici_kodu():
    return "groq" if AKTIF_SAGLAYICI == "gemini" else "gemini"


def _json_anahtar_oku(dosya_yolu):
    global GEMINI_API_KEY, GROQ_API_KEY, API_BEKLEME_LIMITI
    if not os.path.isfile(dosya_yolu):
        return False
    try:
        with open(dosya_yolu, "r", encoding="utf-8") as f:
            veri = json.load(f)
        if isinstance(veri, dict):
            if not GEMINI_API_KEY:
                GEMINI_API_KEY = (
                    veri.get("GEMINI_API_KEY") or veri.get("GOOGLE_API_KEY") or ""
                ).strip() or None
            if not GROQ_API_KEY:
                GROQ_API_KEY = (veri.get("GROQ_API_KEY") or "").strip() or None
            if isinstance(veri.get("API_BEKLEME_LIMITI"), int) and veri["API_BEKLEME_LIMITI"] >= 5:
                API_BEKLEME_LIMITI = veri["API_BEKLEME_LIMITI"]
            return True
    except Exception:
        pass
    return False


def _env_anahtar_oku(dosya_yolu):
    global GEMINI_API_KEY, GROQ_API_KEY
    if not os.path.isfile(dosya_yolu):
        return
    try:
        with open(dosya_yolu, "r", encoding="utf-8") as f:
            for satir in f:
                satir = satir.strip()
                if not satir or satir.startswith("#") or "=" not in satir:
                    continue
                k, v = satir.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if not v:
                    continue
                if k in ("GEMINI_API_KEY", "GOOGLE_API_KEY") and not GEMINI_API_KEY:
                    GEMINI_API_KEY = v
                elif k == "GROQ_API_KEY" and not GROQ_API_KEY:
                    GROQ_API_KEY = v
    except Exception:
        pass


def yerel_anahtarlari_yukle():
    """Ortam değişkeni yoksa USB veya %TEMP%\\WinAjan içindeki anahtar dosyalarından okur."""
    global AKTIF_SAGLAYICI

    okunan = _json_anahtar_oku(USB_ANAHTAR_DOSYASI)
    if ANAHTAR_DOSYASI != USB_ANAHTAR_DOSYASI:
        okunan = _json_anahtar_oku(ANAHTAR_DOSYASI) or okunan

    if not okunan and not os.path.isfile(ANAHTAR_DOSYASI):
        try:
            os.makedirs(YAZILABILIR_DIZIN, exist_ok=True)
            with open(ANAHTAR_DOSYASI, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "GEMINI_API_KEY": "",
                        "GROQ_API_KEY": "",
                        "API_BEKLEME_LIMITI": API_BEKLEME_LIMITI,
                    },
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
        except OSError:
            pass

    if not GEMINI_API_KEY or not GROQ_API_KEY:
        _env_anahtar_oku(ENV_DOSYASI)
        if TEMP_ENV_DOSYASI != ENV_DOSYASI:
            _env_anahtar_oku(TEMP_ENV_DOSYASI)

    AKTIF_SAGLAYICI = "gemini" if GEMINI_API_KEY else "groq"


def yerel_ayarlari_kaydet(gemini_key=None, groq_key=None, bekleme_limit=None):
    """Anahtarları ve bekleme süresini yazılabilir win_ajan_keys.json'a kaydeder."""
    global GEMINI_API_KEY, GROQ_API_KEY, API_BEKLEME_LIMITI
    veri = {}
    kaynak = ANAHTAR_DOSYASI if os.path.isfile(ANAHTAR_DOSYASI) else USB_ANAHTAR_DOSYASI
    if os.path.isfile(kaynak):
        try:
            with open(kaynak, "r", encoding="utf-8") as f:
                mevcut = json.load(f)
            if isinstance(mevcut, dict):
                veri = mevcut
        except Exception:
            veri = {}

    if gemini_key is not None:
        temiz = gemini_key.strip().strip('"').strip("'")
        GEMINI_API_KEY = temiz or None
        if temiz:
            veri["GEMINI_API_KEY"] = temiz
        else:
            veri.pop("GEMINI_API_KEY", None)

    if groq_key is not None:
        temiz = groq_key.strip().strip('"').strip("'")
        GROQ_API_KEY = temiz or None
        if temiz:
            veri["GROQ_API_KEY"] = temiz
        else:
            veri.pop("GROQ_API_KEY", None)

    if bekleme_limit is not None and bekleme_limit >= 5:
        API_BEKLEME_LIMITI = int(bekleme_limit)
        veri["API_BEKLEME_LIMITI"] = API_BEKLEME_LIMITI

    try:
        os.makedirs(YAZILABILIR_DIZIN, exist_ok=True)
        with open(ANAHTAR_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(veri, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


yerel_anahtarlari_yukle()


# ==========================================================
# MODEL YANIT AYIKLAMA & BAĞLANTI DURDURMA
# ==========================================================

def yanit_metnini_ayikla_groq(ham_json):
    veri = json.loads(ham_json)
    if isinstance(veri, dict) and "error" in veri:
        raise ValueError(f"API hatası: {veri['error']}")

    choices = veri.get("choices") if isinstance(veri, dict) else None
    if not choices or not isinstance(choices, list):
        raise ValueError("Sunucudan geçerli 'choices' listesi dönmedi.")

    mesaj = choices[0].get("message") if isinstance(choices[0], dict) else None
    if not isinstance(mesaj, dict):
        raise ValueError("Yanıtta 'message' alanı yok.")

    icerik = mesaj.get("content")
    if isinstance(icerik, list):
        icerik = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in icerik)

    icerik = re.sub(r"<think>.*?</think>", "", str(icerik or ""), flags=re.DOTALL | re.IGNORECASE).strip()
    if not icerik:
        raise ValueError("Model boş içerik döndürdü.")
    return icerik


def yanit_metnini_ayikla_gemini(ham_json):
    veri = json.loads(ham_json)
    if isinstance(veri, dict) and "error" in veri:
        raise ValueError(f"Gemini API hatası: {veri['error']}")

    candidates = veri.get("candidates") if isinstance(veri, dict) else None
    if not candidates or not isinstance(candidates, list):
        geri_bildirim = veri.get("promptFeedback") if isinstance(veri, dict) else None
        raise ValueError(f"Gemini geçerli yanıt üretmedi ({geri_bildirim}).")

    parcalar = (candidates[0].get("content") or {}).get("parts") or []
    metinler = [
        str(p["text"])
        for p in parcalar
        if isinstance(p, dict) and not p.get("thought") and "text" in p
    ]
    icerik = re.sub(r"<think>.*?</think>", "", "".join(metinler), flags=re.DOTALL | re.IGNORECASE).strip()
    if not icerik:
        raise ValueError("Gemini boş içerik döndürdü.")
    return icerik


def istek_durdur(conn):
    if conn is None:
        return
    try:
        if conn.sock is not None:
            try:
                conn.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
    except Exception:
        pass
    try:
        conn.close()
    except Exception:
        pass


# ==========================================================
# MODEL LİSTESİ (GROQ + GEMINI)
# ==========================================================

def groq_modelleri_getir():
    if not GROQ_API_KEY:
        return []
    parca_url = urllib.parse.urlsplit(GROQ_MODELS_URL)
    yol = parca_url.path + (f"?{parca_url.query}" if parca_url.query else "")
    conn = None
    try:
        conn = http.client.HTTPSConnection(parca_url.netloc, timeout=15)
        conn.request("GET", yol, headers={"Authorization": f"Bearer {GROQ_API_KEY}", "User-Agent": "curl/8.0.1"})
        yanit = conn.getresponse()
        ham = yanit.read().decode("utf-8", errors="replace")
        if yanit.status >= 400:
            return []
        veri = json.loads(ham)
        sohbet = [
            m["id"]
            for m in (veri.get("data") or [])
            if isinstance(m, dict) and m.get("id") and m.get("active", True)
            and not any(p in m["id"].lower() for p in GROQ_SOHBET_DISI)
        ]

        def sira(mid):
            return (0, GROQ_TERCIH_SIRASI.index(mid), mid) if mid in GROQ_TERCIH_SIRASI else (1, 0, mid)

        return sorted(sohbet, key=sira)
    except Exception:
        return []
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def gemini_modelleri_getir():
    if not GEMINI_API_KEY:
        return []
    parca_url = urllib.parse.urlsplit(GEMINI_BASE_URL)
    conn = None
    try:
        conn = http.client.HTTPSConnection(parca_url.netloc, timeout=15)
        conn.request("GET", parca_url.path, headers={"x-goog-api-key": GEMINI_API_KEY, "User-Agent": "curl/8.0.1"})
        yanit = conn.getresponse()
        ham = yanit.read().decode("utf-8", errors="replace")
        if yanit.status >= 400:
            return []
        veri = json.loads(ham)
        sohbet = []
        for m in (veri.get("models") or []):
            if not isinstance(m, dict):
                continue
            if "generateContent" not in (m.get("supportedGenerationMethods") or []):
                continue
            ad = m.get("name", "")
            mid = ad[7:] if ad.startswith("models/") else ad
            if mid and not any(p in mid.lower() for p in GEMINI_SOHBET_DISI):
                sohbet.append(mid)

        def sira(mid):
            if mid in GEMINI_TERCIH_SIRASI:
                return (0, GEMINI_TERCIH_SIRASI.index(mid), mid)
            if "flash" in mid.lower():
                return (1, 0, mid)
            return (2, 0, mid)

        return sorted(sohbet, key=sira)
    except Exception:
        return []
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def saglayici_modelleri_listele(saglayici, haric=None):
    modeller = gemini_modelleri_getir() if saglayici == "gemini" else groq_modelleri_getir()
    if haric:
        kalan = [m for m in modeller if m != haric]
        if kalan:
            modeller = kalan
    if not modeller and saglayici == "gemini":
        modeller = [m for m in ("gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro") if m != haric]
    return modeller


def gemini_istek_hazirla(gonderilecek):
    sistem_metni = ""
    icerikler = []
    for msg in gonderilecek:
        rol = msg.get("role")
        metin = str(msg.get("content", ""))
        if rol == "system":
            sistem_metni = (sistem_metni + "\n\n" + metin).strip() if sistem_metni else metin
            continue
        gemini_rol = "model" if rol == "assistant" else "user"
        if icerikler and icerikler[-1]["role"] == gemini_rol:
            icerikler[-1]["parts"][0]["text"] += "\n\n" + metin
        else:
            icerikler.append({"role": gemini_rol, "parts": [{"text": metin}]})

    if not icerikler:
        icerikler = [{"role": "user", "parts": [{"text": "Devam et."}]}]

    yuk = {"contents": icerikler, "generationConfig": {"temperature": 0.2}}
    if sistem_metni:
        yuk["system_instruction"] = {"parts": [{"text": sistem_metni}]}

    model_adi = SAGLAYICI_MODELLERI["gemini"]
    tam_url = f"{GEMINI_BASE_URL}/{urllib.parse.quote(model_adi, safe='.-_')}:generateContent"
    basliklar = {"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY, "User-Agent": "curl/8.0.1"}
    return tam_url, json.dumps(yuk).encode("utf-8"), basliklar


def groq_istek_hazirla(gonderilecek):
    govde = json.dumps({
        "model": SAGLAYICI_MODELLERI["groq"],
        "messages": gonderilecek,
        "temperature": 0.2,
    }).encode("utf-8")
    basliklar = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
        "User-Agent": "curl/8.0.1",
    }
    return GROQ_API_URL, govde, basliklar


# ==========================================================
# WINDOWS KOMUT AYIKLAMA, GÜVENLİK SINIFLANDIRMA & ÇALIŞTIRMA
# ==========================================================

def komut_ayikla(cevap):
    for satir in cevap.splitlines():
        temiz = satir.strip().lstrip("*_`> -").strip()
        m = re.match(r"^KOMUT[\s*_]*:[\s*_`]*(.+)$", temiz, flags=re.IGNORECASE)
        if m:
            return m.group(1).strip().strip("`").strip()
    return ""


YIKICI_ENGEL_RE = re.compile(
    r"\b(format-volume|format\s+[a-z]:|diskpart|cipher\s+/w)\b|"
    r"(rd|rmdir|remove-item)\s+.*(\\windows|c:\\['\"]?$)",
    re.IGNORECASE,
)

RISKLI_IFADE_RE = re.compile(
    r"\b(sc\s+(config|start|stop|delete|create)|net\s+(start|stop)|"
    r"reg\s+(add|delete|import|restore)|set-itemproperty|new-itemproperty|remove-itemproperty|"
    r"restart-service|stop-service|start-service|set-service|"
    r"remove-item|del\b|erase\b|rmdir|rd\b|move-item|copy-item|ren\b|rename-item|"
    r"pnputil\s+/(add-driver|delete-driver|disable-device|enable-device)|"
    r"sfc\s+/scannow|dism\s+.*(/restorehealth|/remove-package)|"
    r"takeown|icacls|stop-process|taskkill|netsh|bcdedit\s+/set|chkdsk\s+.*(/[frx])|"
    r"ipconfig\s+/(flushdns|release|renew)|shutdown|restart-computer|stop-computer)\b",
    re.IGNORECASE,
)

GUVENLI_ONEKLER = (
    "get-service", "get-ciminstance", "get-wmiobject", "get-winevent", "get-eventlog",
    "get-pnpdevice", "get-childitem", "get-itemproperty", "get-content", "get-package",
    "get-netadapter", "get-dnsclient", "get-process", "get-hotfix", "get-volume",
    "test-path", "select-string", "sc query", "sc qc", "reg query", "pnputil /enum",
    "driverquery", "wevtutil qe", "sfc /verifyonly", "systeminfo", "ipconfig",
    "netstat", "tasklist", "whoami", "hostname", "dir ", "type ", "where ",
    "bcdedit /enum", "dism /online /cleanup-image /checkhealth",
    "dism /online /cleanup-image /scanhealth",
)


def komut_siniflandir(komut):
    """(durum, neden, temiz_komut) döndürür: 'guvenli' | 'riskli' | 'gecersiz'."""
    temiz = komut.strip().strip("`").strip()
    if not temiz:
        return "gecersiz", "Boş komut.", ""
    if "\n" in temiz or "\r" in temiz:
        return "gecersiz", "Komut tek satır olmalıdır.", ""
    if YIKICI_ENGEL_RE.search(temiz):
        return "gecersiz", "Disk biçimlendirme veya sistem kök dizinini silen yıkıcı komut engellendi.", ""

    risk_eslesme = RISKLI_IFADE_RE.findall(temiz)
    if risk_eslesme:
        return "riskli", "Sistem yapılandırmasını, servisleri, sürücüleri veya dosyaları değiştiren yetkili işlem.", temiz

    if re.search(r"(;|&&|\|\||>)", temiz):
        return "riskli", "Komut yönlendirme veya zincirleme işlem içeriyor.", temiz

    kucuk = temiz.lower()
    if any(kucuk.startswith(onek) for onek in GUVENLI_ONEKLER):
        return "guvenli", "", temiz

    return "riskli", "Standart salt-okunur liste dışında özel PowerShell/CMD komutu.", temiz


def kayit_yedekle(komut):
    """reg add/delete öncesi hedef anahtarın .reg yedeğini backups/ klasörüne alır."""
    if sys.platform != "win32":
        return None
    m = re.search(r"""reg\s+(?:add|delete)\s+["']?([^\s"']+)""", komut, flags=re.IGNORECASE)
    if not m:
        return None
    anahtar = m.group(1)
    try:
        os.makedirs(YEDEK_DIZINI, exist_ok=True)
    except OSError:
        return None
    damga = datetime.now().strftime("%Y%m%d_%H%M%S")
    guvenli_ad = re.sub(r"[^A-Za-z0-9_-]", "_", anahtar)[:45]
    hedef = os.path.join(YEDEK_DIZINI, f"yedek_{guvenli_ad}_{damga}.reg")
    kwargs = {"capture_output": True, "timeout": 20}
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        res = subprocess.run(["reg", "export", anahtar, hedef, "/y"], **kwargs)
        if res.returncode == 0:
            log_yaz("KAYIT YEDEĞİ ALINDI", f"{anahtar} -> {hedef}")
            return hedef
    except Exception:
        pass
    return None


def windows_komut_calistir(komut):
    """Komutu siyah konsol açmadan PowerShell ile çalıştırır."""
    kwargs = {"capture_output": True, "timeout": KOMUT_TIMEOUT}
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    ps_komut = f"[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; {komut}"
    try:
        sonuc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_komut],
            **kwargs,
        )
    except subprocess.TimeoutExpired:
        return f"(Komut {KOMUT_TIMEOUT} saniyede tamamlanmadı, zaman aşımı.)"
    except FileNotFoundError:
        return "(PowerShell bulunamadı.)"
    except OSError as e:
        return f"(Komut çalıştırılamadı: {e})"

    cikti = (
        sonuc.stdout.decode("utf-8", errors="replace")
        + "\n"
        + sonuc.stderr.decode("utf-8", errors="replace")
    ).strip()
    if not cikti:
        cikti = f"(Komut çalıştı, çıktı yok. Çıkış kodu: {sonuc.returncode})"
    elif sonuc.returncode != 0:
        cikti += f"\n(Çıkış kodu: {sonuc.returncode})"
    return cikti


def sistem_ozeti_al():
    import platform
    yetki = "Yönetici (Admin)" if yonetici_mi() else "Standart Kullanıcı"
    log_konum = "USB Salt-Okunur · Log: %TEMP%\\WinAjan" if YAZMA_KORUMALI else "Log: Uygulama Dizini"
    return f"{platform.system()} {platform.release()} · Yetki: {yetki} · {log_konum}"


# ==========================================================
# MASAÜSTÜ ARAYÜZÜ (480 x 680, Göz Dostu Koyu Tema)
# ==========================================================

RENK_BG = "#0F172A"
RENK_PANEL = "#1E293B"
RENK_ALAN = "#0B1120"
RENK_KENAR = "#334155"
RENK_YAZI = "#E2E8F0"
RENK_SOLUK = "#94A3B8"
RENK_VURGU = "#38BDF8"
RENK_YESIL = "#16A34A"
RENK_YESIL_YAZI = "#4ADE80"
RENK_AMBER = "#D97706"
RENK_AMBER_YAZI = "#FBBF24"
RENK_KIRMIZI = "#DC2626"
RENK_KIRMIZI_YAZI = "#F87171"


class WinAjanPenceresi:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("WinAjan — Windows Teknik Servis Yapay Zekâ Ajanı")
        self.root.geometry("480x680")
        self.root.minsize(420, 560)
        self.root.configure(bg=RENK_BG)

        self.ui_kuyruk = queue.Queue()
        self.kapat_bayragi = threading.Event()
        self.aktif_conn = None
        self.aktif_iptal_bayragi = None
        self.beklenen_cevap_olayi = None
        self.beklenen_cevap_kutusu = None
        self.aktif_kisayollar = {}
        self.kisayol_aktif = False
        self.sistem_bilgisi = sistem_ozeti_al()

        self._arayuz_kur()
        self._kisayollari_bagla()
        self.root.protocol("WM_DELETE_WINDOW", self._kapat)

        self.root.after(80, self._kuyrugu_isle)
        threading.Thread(target=self._oturum_dongusu, daemon=True).start()

    def _arayuz_kur(self):
        ust = tk.Frame(self.root, bg=RENK_PANEL, highlightthickness=1, highlightbackground=RENK_KENAR)
        ust.pack(fill=tk.X, padx=8, pady=(8, 4))

        ust_satir1 = tk.Frame(ust, bg=RENK_PANEL)
        ust_satir1.pack(fill=tk.X, padx=8, pady=(6, 2))

        self.btn_ayarlar = tk.Button(
            ust_satir1, text="Ayarlar", command=self._ayarlar_penceresi_ac,
            bg="#334155", fg=RENK_YAZI, relief=tk.FLAT, font=("Segoe UI", 8),
            padx=8, pady=2, cursor="hand2"
        )
        self.btn_ayarlar.pack(side=tk.RIGHT, padx=(4, 0))

        self.btn_loglar = tk.Button(
            ust_satir1, text="Loglar", command=self._loglar_penceresi_ac,
            bg="#334155", fg=RENK_VURGU, relief=tk.FLAT, font=("Segoe UI", 8),
            padx=8, pady=2, cursor="hand2"
        )
        self.btn_loglar.pack(side=tk.RIGHT, padx=(6, 0))

        if not yonetici_mi():
            self.btn_uac = tk.Button(
                ust_satir1, text="Yönetici İzni Al", command=self._uac_yukselt_tikla,
                bg=RENK_AMBER, fg="#FFFFFF", relief=tk.FLAT, font=("Segoe UI", 8, "bold"),
                padx=8, pady=2, cursor="hand2"
            )
            self.btn_uac.pack(side=tk.RIGHT, padx=(6, 0))

        self.lbl_saglayici = tk.Label(
            ust_satir1, text=self._saglayici_metni(), bg=RENK_PANEL, fg=RENK_VURGU,
            font=("Segoe UI", 9, "bold"), anchor="w", justify=tk.LEFT
        )
        self.lbl_saglayici.pack(side=tk.LEFT, fill=tk.X, expand=True)

        ust_satir2 = tk.Frame(ust, bg=RENK_PANEL)
        ust_satir2.pack(fill=tk.X, padx=8, pady=(0, 6))

        yetki_renk = RENK_YESIL_YAZI if yonetici_mi() else RENK_AMBER_YAZI
        self.lbl_sistem = tk.Label(
            ust_satir2, text=self.sistem_bilgisi, bg=RENK_PANEL, fg=yetki_renk,
            font=("Segoe UI", 8), anchor="w", justify=tk.LEFT, wraplength=440
        )
        self.lbl_sistem.pack(fill=tk.X)

        govde = tk.Frame(self.root, bg=RENK_BG)
        govde.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        self.ekran = scrolledtext.ScrolledText(
            govde, wrap=tk.WORD, bg=RENK_ALAN, fg=RENK_YAZI, insertbackground=RENK_YAZI,
            relief=tk.FLAT, highlightthickness=1, highlightbackground=RENK_KENAR,
            font=("Segoe UI", 9), padx=10, pady=10, state=tk.DISABLED
        )
        self.ekran.pack(fill=tk.BOTH, expand=True)

        self.ekran.tag_config("bilgi", foreground=RENK_SOLUK)
        self.ekran.tag_config("hedef", foreground=RENK_VURGU, font=("Segoe UI", 9, "bold"))
        self.ekran.tag_config("ajan", foreground=RENK_YAZI)
        self.ekran.tag_config("komut", foreground=RENK_AMBER_YAZI, font=("Consolas", 9, "bold"))
        self.ekran.tag_config("cikti", foreground="#CBD5E1", font=("Consolas", 8))
        self.ekran.tag_config("basari", foreground=RENK_YESIL_YAZI, font=("Segoe UI", 9, "bold"))
        self.ekran.tag_config("hata", foreground=RENK_KIRMIZI_YAZI)

        self.dusunme_cerceve = tk.Frame(
            self.root, bg=RENK_PANEL, highlightthickness=1, highlightbackground=RENK_KENAR
        )
        self.btn_durdur = tk.Button(
            self.dusunme_cerceve, text="Durdur (Esc)", command=self._istegi_durdur_tikla,
            bg=RENK_KIRMIZI, fg="#FFFFFF", relief=tk.FLAT, font=("Segoe UI", 8, "bold"),
            padx=8, pady=3, cursor="hand2"
        )
        self.btn_durdur.pack(side=tk.RIGHT, padx=6, pady=4)

        self.lbl_dusunme = tk.Label(
            self.dusunme_cerceve, text="", bg=RENK_PANEL, fg=RENK_VURGU,
            font=("Segoe UI", 9), anchor="w", justify=tk.LEFT
        )
        self.lbl_dusunme.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8, pady=5)

        self.alt_cerceve = tk.Frame(
            self.root, bg=RENK_PANEL, highlightthickness=1, highlightbackground=RENK_KENAR
        )
        self.alt_cerceve.pack(fill=tk.X, padx=8, pady=(4, 8))

        self.lbl_soru = tk.Label(
            self.alt_cerceve, text="Hazırlanıyor...", bg=RENK_PANEL, fg=RENK_YAZI,
            font=("Segoe UI", 9, "bold"), anchor="w", justify=tk.LEFT, wraplength=440
        )
        self.lbl_soru.pack(fill=tk.X, padx=8, pady=(6, 4))

        self.buton_kutusu = tk.Frame(self.alt_cerceve, bg=RENK_PANEL)
        self.buton_kutusu.pack(fill=tk.X, padx=8, pady=(0, 6))

        self.girdi_cerceve = tk.Frame(self.alt_cerceve, bg=RENK_PANEL)
        self.txt_girdi = tk.Entry(
            self.girdi_cerceve, bg=RENK_ALAN, fg=RENK_YAZI, insertbackground=RENK_YAZI,
            relief=tk.FLAT, highlightthickness=1, highlightbackground=RENK_KENAR, font=("Segoe UI", 9)
        )
        self.txt_girdi.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=5, padx=(0, 6))
        self.txt_girdi.bind("<Return>", lambda _e: self._metin_gonder())

        self.btn_gonder = tk.Button(
            self.girdi_cerceve, text="Gönder (Enter)", command=self._metin_gonder,
            bg=RENK_VURGU, fg="#0B1120", relief=tk.FLAT, font=("Segoe UI", 8, "bold"),
            padx=10, pady=4, cursor="hand2"
        )
        self.btn_gonder.pack(side=tk.RIGHT)

    def _uac_yukselt_tikla(self):
        if yonetici_olarak_yeniden_baslat():
            self._kapat()
        else:
            self._yazi_ekle("hata", "Yönetici izni (UAC) kullanıcı tarafından iptal edildi.")

    def _kisayollari_bagla(self):
        self.root.bind("<KeyPress>", self._tus_basildi)
        self.root.bind("<Escape>", lambda _e: self._esc_basildi())

    def _tus_basildi(self, event):
        if not self.kisayol_aktif or event.widget.winfo_toplevel() != self.root:
            return
        if isinstance(self.root.focus_get(), (tk.Entry, tk.Text)):
            return
        tus = (event.char or "").lower()
        if event.keysym == "Return" and "enter" in self.aktif_kisayollar:
            self._cevap_ver(self.aktif_kisayollar["enter"])
            return
        if tus in self.aktif_kisayollar:
            self._cevap_ver(self.aktif_kisayollar[tus])

    def _esc_basildi(self):
        if self.aktif_iptal_bayragi is not None and not self.aktif_iptal_bayragi.is_set():
            self._istegi_durdur_tikla()
            return
        if self.kisayol_aktif and "esc" in self.aktif_kisayollar:
            self._cevap_ver(self.aktif_kisayollar["esc"])

    def _saglayici_metni(self):
        return f"{saglayici_adi(AKTIF_SAGLAYICI)} · {SAGLAYICI_MODELLERI[AKTIF_SAGLAYICI]}"

    def _yazi_ekle(self, tag, metin):
        self.ekran.configure(state=tk.NORMAL)
        self.ekran.insert(tk.END, metin.rstrip() + "\n\n", tag)
        self.ekran.see(tk.END)
        self.ekran.configure(state=tk.DISABLED)

    def _buton_satiri_olustur(self, tanimlar):
        for w in self.buton_kutusu.winfo_children():
            w.destroy()
        self.girdi_cerceve.pack_forget()
        self.buton_kutusu.pack(fill=tk.X, padx=8, pady=(0, 8))
        self.aktif_kisayollar = {}
        self.kisayol_aktif = True

        satir_frame = None
        for idx, (etiket, deger, bg, fg, tuslar) in enumerate(tanimlar):
            if idx % 2 == 0:
                satir_frame = tk.Frame(self.buton_kutusu, bg=RENK_PANEL)
                satir_frame.pack(fill=tk.X, pady=2)
            btn = tk.Button(
                satir_frame, text=etiket, command=lambda v=deger: self._cevap_ver(v),
                bg=bg, fg=fg, relief=tk.FLAT, font=("Segoe UI", 8, "bold"),
                pady=6, cursor="hand2"
            )
            btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
            for t in tuslar:
                self.aktif_kisayollar[t] = deger
        self.root.focus_set()

    def _metin_alani_goster(self, soru_metni, varsayilan=""):
        for w in self.buton_kutusu.winfo_children():
            w.destroy()
        self.buton_kutusu.pack_forget()
        self.kisayol_aktif = False
        self.aktif_kisayollar = {}
        self.lbl_soru.configure(text=soru_metni)
        self.girdi_cerceve.pack(fill=tk.X, padx=8, pady=(0, 8))
        self.txt_girdi.delete(0, tk.END)
        if varsayilan:
            self.txt_girdi.insert(0, varsayilan)
        self.txt_girdi.focus_set()

    def _metin_gonder(self):
        if self.beklenen_cevap_olayi is None:
            return
        metin = self.txt_girdi.get().strip()
        self.txt_girdi.delete(0, tk.END)
        self._cevap_ver(metin)

    def _cevap_ver(self, deger):
        if self.beklenen_cevap_olayi is None:
            return
        olay = self.beklenen_cevap_olayi
        kutu = self.beklenen_cevap_kutusu
        self.beklenen_cevap_olayi = None
        self.beklenen_cevap_kutusu = None
        self.kisayol_aktif = False
        self.aktif_kisayollar = {}
        for w in self.buton_kutusu.winfo_children():
            w.destroy()
        self.girdi_cerceve.pack_forget()
        self.lbl_soru.configure(text="İşlem sürüyor...")
        kutu["deger"] = deger
        olay.set()

    def _istegi_durdur_tikla(self):
        if self.aktif_iptal_bayragi is not None:
            self.aktif_iptal_bayragi.set()
        if self.aktif_conn is not None:
            istek_durdur(self.aktif_conn)

    def _ayarlar_penceresi_ac(self):
        pencere = tk.Toplevel(self.root)
        pencere.title("API Anahtarları ve Ayarlar")
        pencere.geometry("380x295")
        pencere.configure(bg=RENK_BG)
        pencere.transient(self.root)
        pencere.grab_set()

        tk.Label(pencere, text="Google Gemini API Key (GEMINI_API_KEY)", bg=RENK_BG, fg=RENK_YAZI, font=("Segoe UI", 8, "bold"), anchor="w").pack(fill=tk.X, padx=12, pady=(12, 2))
        ent_gem = tk.Entry(pencere, bg=RENK_ALAN, fg=RENK_YAZI, insertbackground=RENK_YAZI, relief=tk.FLAT, highlightthickness=1, highlightbackground=RENK_KENAR, font=("Consolas", 8))
        ent_gem.pack(fill=tk.X, padx=12, ipady=4)
        if GEMINI_API_KEY:
            ent_gem.insert(0, GEMINI_API_KEY)

        tk.Label(pencere, text="Groq API Key (GROQ_API_KEY)", bg=RENK_BG, fg=RENK_YAZI, font=("Segoe UI", 8, "bold"), anchor="w").pack(fill=tk.X, padx=12, pady=(10, 2))
        ent_groq = tk.Entry(pencere, bg=RENK_ALAN, fg=RENK_YAZI, insertbackground=RENK_YAZI, relief=tk.FLAT, highlightthickness=1, highlightbackground=RENK_KENAR, font=("Consolas", 8))
        ent_groq.pack(fill=tk.X, padx=12, ipady=4)
        if GROQ_API_KEY:
            ent_groq.insert(0, GROQ_API_KEY)

        tk.Label(pencere, text="İstek Bekleme Süresi (saniye, en az 5)", bg=RENK_BG, fg=RENK_YAZI, font=("Segoe UI", 8, "bold"), anchor="w").pack(fill=tk.X, padx=12, pady=(10, 2))
        ent_sure = tk.Entry(pencere, bg=RENK_ALAN, fg=RENK_YAZI, insertbackground=RENK_YAZI, relief=tk.FLAT, highlightthickness=1, highlightbackground=RENK_KENAR, font=("Consolas", 9))
        ent_sure.pack(fill=tk.X, padx=12, ipady=4)
        ent_sure.insert(0, str(API_BEKLEME_LIMITI))

        kayit_bilgi = (
            f"Yazma korumalı USB algılandı; ayarlar: {ANAHTAR_DOSYASI}"
            if YAZMA_KORUMALI
            else f"Anahtarlar yerel dosyaya kaydedilir: {ANAHTAR_DOSYASI}"
        )
        tk.Label(pencere, text=kayit_bilgi, bg=RENK_BG, fg=RENK_SOLUK, font=("Segoe UI", 7), anchor="w", wraplength=356, justify=tk.LEFT).pack(fill=tk.X, padx=12, pady=(8, 6))

        def kaydet():
            try:
                sure = max(5, int(ent_sure.get().strip()))
            except ValueError:
                sure = API_BEKLEME_LIMITI
            yerel_ayarlari_kaydet(gemini_key=ent_gem.get(), groq_key=ent_groq.get(), bekleme_limit=sure)
            self.lbl_saglayici.configure(text=self._saglayici_metni())
            pencere.destroy()

        tk.Button(pencere, text="Kaydet", command=kaydet, bg=RENK_YESIL, fg="#FFFFFF", relief=tk.FLAT, font=("Segoe UI", 9, "bold"), pady=6, cursor="hand2").pack(fill=tk.X, padx=12, pady=(4, 10))
        pencere.bind("<Escape>", lambda _e: pencere.destroy())
        pencere.bind("<Return>", lambda _e: kaydet())

    def _loglar_penceresi_ac(self):
        pencere = tk.Toplevel(self.root)
        pencere.title("WinAjan — Oturum Log Kayıtları")
        pencere.geometry("560x440")
        pencere.minsize(440, 320)
        pencere.configure(bg=RENK_BG)
        pencere.transient(self.root)

        ust_bilgi = tk.Frame(pencere, bg=RENK_PANEL, highlightthickness=1, highlightbackground=RENK_KENAR)
        ust_bilgi.pack(fill=tk.X, padx=10, pady=(10, 6))

        mod_etiket = (
            "Yazma korumalı USB bellek algılandı -> Loglar %TEMP%\\WinAjan altında tutuluyor:"
            if YAZMA_KORUMALI
            else "Taşınabilir yazılabilir dizin -> Loglar uygulama yanında tutuluyor:"
        )
        tk.Label(ust_bilgi, text=mod_etiket, bg=RENK_PANEL, fg=RENK_AMBER_YAZI if YAZMA_KORUMALI else RENK_YESIL_YAZI, font=("Segoe UI", 8, "bold"), anchor="w").pack(fill=tk.X, padx=8, pady=(6, 0))
        tk.Label(ust_bilgi, text=LOG_DOSYASI, bg=RENK_PANEL, fg=RENK_SOLUK, font=("Consolas", 8), anchor="w").pack(fill=tk.X, padx=8, pady=(2, 6))

        log_alani = scrolledtext.ScrolledText(
            pencere, wrap=tk.WORD, bg=RENK_ALAN, fg=RENK_YAZI,
            relief=tk.FLAT, highlightthickness=1, highlightbackground=RENK_KENAR,
            font=("Consolas", 8), padx=10, pady=10, state=tk.DISABLED
        )
        log_alani.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 6))

        lbl_durum = tk.Label(pencere, text="", bg=RENK_BG, fg=RENK_YESIL_YAZI, font=("Segoe UI", 8), anchor="w")
        lbl_durum.pack(fill=tk.X, padx=10)

        def icerigi_yukle():
            if os.path.isfile(LOG_DOSYASI):
                try:
                    with open(LOG_DOSYASI, "r", encoding="utf-8", errors="replace") as f:
                        veri = f.read()
                    if len(veri) > 40000:
                        veri = "... (önceki satırlar kırpıldı)\n\n" + veri[-40000:]
                except OSError as e:
                    veri = f"Log dosyası okunamadı: {e}"
            else:
                veri = "Henüz log kaydı oluşturulmamış."

            log_alani.configure(state=tk.NORMAL)
            log_alani.delete("1.0", tk.END)
            log_alani.insert(tk.END, veri)
            log_alani.see(tk.END)
            log_alani.configure(state=tk.DISABLED)

        def klasor_ac():
            try:
                os.makedirs(YAZILABILIR_DIZIN, exist_ok=True)
                if sys.platform == "win32":
                    os.startfile(YAZILABILIR_DIZIN)
                else:
                    lbl_durum.configure(text=f"Klasör yolu: {YAZILABILIR_DIZIN}", fg=RENK_VURGU)
            except Exception as e:
                lbl_durum.configure(text=f"Klasör açılamadı: {e}", fg=RENK_KIRMIZI_YAZI)

        def masaustune_kaydet():
            if not os.path.isfile(LOG_DOSYASI):
                lbl_durum.configure(text="Kopyalanacak log dosyası henüz yok.", fg=RENK_AMBER_YAZI)
                return
            masaustu = os.path.join(os.path.expanduser("~"), "Desktop")
            hedef_dizin = masaustu if os.path.isdir(masaustu) else tempfile.gettempdir()
            damga = datetime.now().strftime("%Y%m%d_%H%M%S")
            hedef = os.path.join(hedef_dizin, f"win_ajan_log_{damga}.txt")
            try:
                shutil.copy2(LOG_DOSYASI, hedef)
                lbl_durum.configure(text=f"Kopyalandı: {hedef}", fg=RENK_YESIL_YAZI)
            except OSError as e:
                lbl_durum.configure(text=f"Kaydetme hatası: {e}", fg=RENK_KIRMIZI_YAZI)

        alt_btn = tk.Frame(pencere, bg=RENK_BG)
        alt_btn.pack(fill=tk.X, padx=10, pady=(4, 10))

        tk.Button(alt_btn, text="Yenile", command=icerigi_yukle, bg="#334155", fg=RENK_YAZI, relief=tk.FLAT, font=("Segoe UI", 8, "bold"), padx=10, pady=5, cursor="hand2").pack(side=tk.LEFT)
        tk.Button(alt_btn, text="Klasörü Aç", command=klasor_ac, bg="#334155", fg=RENK_VURGU, relief=tk.FLAT, font=("Segoe UI", 8, "bold"), padx=10, pady=5, cursor="hand2").pack(side=tk.LEFT, padx=(6, 0))
        tk.Button(alt_btn, text="Masaüstüne Kaydet", command=masaustune_kaydet, bg=RENK_YESIL, fg="#FFFFFF", relief=tk.FLAT, font=("Segoe UI", 8, "bold"), padx=10, pady=5, cursor="hand2").pack(side=tk.LEFT, padx=(6, 0))
        tk.Button(alt_btn, text="Kapat", command=pencere.destroy, bg="#1E293B", fg=RENK_SOLUK, relief=tk.FLAT, font=("Segoe UI", 8), padx=10, pady=5, cursor="hand2").pack(side=tk.RIGHT)

        icerigi_yukle()
        pencere.bind("<Escape>", lambda _e: pencere.destroy())

    def _model_listesi_modal(self, saglayici, modeller, olay, kutu):
        pencere = tk.Toplevel(self.root)
        pencere.title(f"{saglayici_adi(saglayici)} Model Seçimi")
        pencere.geometry("370x320")
        pencere.configure(bg=RENK_BG)
        pencere.transient(self.root)
        pencere.grab_set()

        tk.Label(pencere, text=f"{saglayici_adi(saglayici)} için kullanılacak modeli seçin:", bg=RENK_BG, fg=RENK_YAZI, font=("Segoe UI", 9, "bold"), anchor="w").pack(fill=tk.X, padx=10, pady=(10, 6))

        liste = tk.Listbox(pencere, bg=RENK_ALAN, fg=RENK_YAZI, selectbackground=RENK_VURGU, selectforeground="#0B1120", relief=tk.FLAT, highlightthickness=1, highlightbackground=RENK_KENAR, font=("Consolas", 9))
        liste.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 8))
        for i, m in enumerate(modeller):
            liste.insert(tk.END, f"{m} (önerilen)" if i == 0 else m)
        liste.selection_set(0)
        liste.focus_set()

        def sec():
            idx = liste.curselection()
            kutu["deger"] = modeller[idx[0]] if idx else modeller[0]
            pencere.destroy()
            olay.set()

        def iptal():
            kutu["deger"] = None
            pencere.destroy()
            olay.set()

        liste.bind("<Double-Button-1>", lambda _e: sec())
        pencere.bind("<Return>", lambda _e: sec())
        pencere.bind("<Escape>", lambda _e: iptal())
        pencere.protocol("WM_DELETE_WINDOW", iptal)
        tk.Button(pencere, text="Seçilen Modeli Kullan (Enter)", command=sec, bg=RENK_VURGU, fg="#0B1120", relief=tk.FLAT, font=("Segoe UI", 9, "bold"), pady=6, cursor="hand2").pack(fill=tk.X, padx=10, pady=(0, 10))

    def _kuyrugu_isle(self):
        if self.kapat_bayragi.is_set():
            return
        try:
            while True:
                islem = self.ui_kuyruk.get_nowait()
                tip = islem[0]
                if tip == "yaz":
                    self._yazi_ekle(islem[1], islem[2])
                elif tip == "ust_guncelle":
                    self.lbl_saglayici.configure(text=self._saglayici_metni())
                elif tip == "dusunme":
                    _, aktif, metin = islem
                    if aktif:
                        self.lbl_dusunme.configure(text=metin)
                        if not self.dusunme_cerceve.winfo_ismapped():
                            self.dusunme_cerceve.pack(fill=tk.X, padx=8, pady=2, before=self.alt_cerceve)
                    else:
                        self.dusunme_cerceve.pack_forget()
                elif tip == "soru_buton":
                    _, soru_metni, tanimlar, olay, kutu = islem
                    self.beklenen_cevap_olayi = olay
                    self.beklenen_cevap_kutusu = kutu
                    self.lbl_soru.configure(text=soru_metni)
                    self._buton_satiri_olustur(tanimlar)
                elif tip == "soru_metin":
                    _, soru_metni, varsayilan, olay, kutu = islem
                    self.beklenen_cevap_olayi = olay
                    self.beklenen_cevap_kutusu = kutu
                    self._metin_alani_goster(soru_metni, varsayilan)
                elif tip == "model_sec":
                    _, saglayici, modeller, olay, kutu = islem
                    self._model_listesi_modal(saglayici, modeller, olay, kutu)
                elif tip == "kapat":
                    self._kapat()
                    return
        except queue.Empty:
            pass
        self.root.after(80, self._kuyrugu_isle)

    def _ui_yaz(self, tag, metin):
        self.ui_kuyruk.put(("yaz", tag, metin))

    def _ui_ust(self):
        self.ui_kuyruk.put(("ust_guncelle",))

    def _ui_buton_sor(self, soru_metni, tanimlar):
        olay = threading.Event()
        kutu = {"deger": None}
        self.ui_kuyruk.put(("soru_buton", soru_metni, tanimlar, olay, kutu))
        while not olay.wait(0.2):
            if self.kapat_bayragi.is_set():
                return "q"
        return kutu["deger"]

    def _ui_metin_sor(self, soru_metni, varsayilan=""):
        olay = threading.Event()
        kutu = {"deger": None}
        self.ui_kuyruk.put(("soru_metin", soru_metni, varsayilan, olay, kutu))
        while not olay.wait(0.2):
            if self.kapat_bayragi.is_set():
                return None
        return kutu["deger"]

    def _ui_model_sec(self, saglayici, haric=None):
        modeller = saglayici_modelleri_listele(saglayici, haric=haric)
        DOGRULANAN_SAGLAYICILAR.add(saglayici)
        if not modeller:
            return True
        if haric is None and SAGLAYICI_MODELLERI[saglayici] in modeller:
            return True

        olay = threading.Event()
        kutu = {"deger": None}
        self.ui_kuyruk.put(("model_sec", saglayici, modeller, olay, kutu))
        while not olay.wait(0.2):
            if self.kapat_bayragi.is_set():
                return False
        if kutu["deger"]:
            SAGLAYICI_MODELLERI[saglayici] = kutu["deger"]
            self._ui_ust()
            return True
        return False

    def _anahtar_iste_gui(self, saglayici):
        if saglayici_anahtari(saglayici):
            return True
        env_ad = "GEMINI_API_KEY" if saglayici == "gemini" else "GROQ_API_KEY"
        girilen = self._ui_metin_sor(f"{saglayici_adi(saglayici)} anahtarını ({env_ad}) yapıştırın:")
        if not girilen:
            return False
        yerel_ayarlari_kaydet(**({"gemini_key": girilen} if saglayici == "gemini" else {"groq_key": girilen}))
        self._ui_yaz("bilgi", f"{env_ad} win_ajan_keys.json dosyasına kaydedildi.")
        self._ui_ust()
        return True

    def _saglayiciya_gec(self, yeni_saglayici):
        global AKTIF_SAGLAYICI
        if not self._anahtar_iste_gui(yeni_saglayici):
            return False
        AKTIF_SAGLAYICI = yeni_saglayici
        if yeni_saglayici not in DOGRULANAN_SAGLAYICILAR and not self._ui_model_sec(yeni_saglayici):
            return False
        self._ui_ust()
        self._ui_yaz("bilgi", f"Sağlayıcı değişti: {saglayici_adi(AKTIF_SAGLAYICI)} | {SAGLAYICI_MODELLERI[AKTIF_SAGLAYICI]}")
        log_yaz("SAĞLAYICI DEĞİŞTİRİLDİ", f"{AKTIF_SAGLAYICI} | {SAGLAYICI_MODELLERI[AKTIF_SAGLAYICI]}")
        return True

    def _sor(self, mesajlar):
        gonderilecek = mesajlar[:2] + mesajlar[-SON_MESAJ_SAYISI:] if len(mesajlar) > SON_MESAJ_SAYISI + 2 else mesajlar
        saglayici = AKTIF_SAGLAYICI
        model_adi = SAGLAYICI_MODELLERI[saglayici]
        hedef_url, govde, basliklar = (
            gemini_istek_hazirla(gonderilecek) if saglayici == "gemini" else groq_istek_hazirla(gonderilecek)
        )
        parca_url = urllib.parse.urlsplit(hedef_url)
        yol = parca_url.path + (f"?{parca_url.query}" if parca_url.query else "")

        sonuc = {"durum": "hata", "icerik": None, "hata": ""}
        bitti = threading.Event()
        iptal = threading.Event()
        self.aktif_iptal_bayragi = iptal
        conn_kutu = {"conn": None}

        def calis():
            conn = None
            try:
                conn = http.client.HTTPSConnection(parca_url.netloc, timeout=API_BEKLEME_LIMITI)
                conn_kutu["conn"] = conn
                self.aktif_conn = conn
                conn.request("POST", yol, body=govde, headers=basliklar)
                yanit = conn.getresponse()
                ham = yanit.read().decode("utf-8", errors="replace")
                if iptal.is_set():
                    return
                if yanit.status >= 400:
                    sonuc["durum"] = "rate_limit" if yanit.status == 429 else ("model_hata" if yanit.status == 404 else "hata")
                    sonuc["hata"] = f"[HTTP HATASI {yanit.status}] {ham[:400]}"
                    return
                sonuc["icerik"] = yanit_metnini_ayikla_gemini(ham) if saglayici == "gemini" else yanit_metnini_ayikla_groq(ham)
                sonuc["durum"] = "ok"
            except (TimeoutError, socket.timeout):
                if not iptal.is_set():
                    sonuc["durum"] = "timeout"
            except Exception as e:
                if not iptal.is_set():
                    sonuc["durum"] = "hata"
                    sonuc["hata"] = str(e)
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
                bitti.set()

        threading.Thread(target=calis, daemon=True).start()
        baslangic = time.monotonic()
        etiket = f"{saglayici_adi(saglayici)}/{model_adi}"
        try:
            while not bitti.wait(0.4):
                if self.kapat_bayragi.is_set() or iptal.is_set():
                    istek_durdur(conn_kutu["conn"])
                    return "iptal", None
                gecen = int(time.monotonic() - baslangic)
                self.ui_kuyruk.put(("dusunme", True, f"Ajan düşünüyor ({etiket})... {gecen}/{API_BEKLEME_LIMITI} sn"))
                if time.monotonic() - baslangic >= API_BEKLEME_LIMITI:
                    iptal.set()
                    istek_durdur(conn_kutu["conn"])
                    return "timeout", None
        finally:
            self.ui_kuyruk.put(("dusunme", False, ""))
            self.aktif_conn = None
            self.aktif_iptal_bayragi = None

        if iptal.is_set():
            return "iptal", None
        if sonuc["durum"] != "ok":
            if sonuc["hata"]:
                self._ui_yaz("hata", sonuc["hata"])
                log_yaz("API HATASI", sonuc["hata"])
            return sonuc["durum"], None
        return "ok", sonuc["icerik"]

    def _baslangic_hazirla(self):
        global AKTIF_SAGLAYICI
        while not GEMINI_API_KEY and not GROQ_API_KEY:
            if self.kapat_bayragi.is_set():
                return False
            sec = self._ui_buton_sor(
                "API anahtarı bulunamadı. Hangi sağlayıcıyı girmek istersiniz?",
                [
                    ("Google Gemini Anahtarı (G)", "gemini", RENK_VURGU, "#0B1120", ["g", "enter"]),
                    ("Groq Anahtarı (R)", "groq", "#334155", RENK_YAZI, ["r"]),
                    ("Çıkış (Q)", "q", RENK_KIRMIZI, "#FFFFFF", ["q", "esc"]),
                ],
            )
            if sec in ("q", None):
                return False
            self._anahtar_iste_gui(sec)

        if GEMINI_API_KEY and GROQ_API_KEY:
            sec = self._ui_buton_sor(
                "İki sağlayıcı da hazır. Hangisiyle başlansın?",
                [
                    ("Google Gemini (1 / Enter)", "gemini", RENK_VURGU, "#0B1120", ["1", "enter"]),
                    ("Groq (2)", "groq", "#334155", RENK_YAZI, ["2"]),
                ],
            )
            if sec == "q":
                return False
            AKTIF_SAGLAYICI = "groq" if sec == "groq" else "gemini"
        elif GEMINI_API_KEY:
            AKTIF_SAGLAYICI = "gemini"
        else:
            AKTIF_SAGLAYICI = "groq"

        self._ui_ust()
        if not self._ui_model_sec(AKTIF_SAGLAYICI):
            return False

        self._ui_yaz("bilgi", f"Sistem hazır: {self.sistem_bilgisi}")
        log_yaz("OTURUM BAŞLADI", f"{AKTIF_SAGLAYICI}:{SAGLAYICI_MODELLERI[AKTIF_SAGLAYICI]} | {self.sistem_bilgisi}")
        return True

    def _oturum_dongusu(self):
        if not self._baslangic_hazirla():
            self.ui_kuyruk.put(("kapat",))
            return

        while not self.kapat_bayragi.is_set():
            istek = self._ui_metin_sor("Windows'ta yaşadığınız sorunu veya hata kodunu yazın:")
            if istek is None:
                break
            if not istek:
                continue

            self._ui_yaz("hedef", f"HEDEF: {istek}")
            log_yaz("YENİ GÖREV", istek)
            mesajlar = [
                {"role": "system", "content": SISTEM_TALIMATI},
                {"role": "user", "content": f"Sistem bilgisi: {self.sistem_bilgisi}\nSorunum: {istek}"},
            ]
            if self._gorev_yurut(mesajlar) == "q":
                break

        log_yaz("OTURUM BİTTİ")
        self.ui_kuyruk.put(("kapat",))

    def _gorev_yurut(self, mesajlar):
        ardisik_red = 0
        while not self.kapat_bayragi.is_set():
            durum, cevap = self._sor(mesajlar)

            if durum == "model_hata":
                if not self._ui_model_sec(AKTIF_SAGLAYICI, haric=SAGLAYICI_MODELLERI[AKTIF_SAGLAYICI]):
                    return "q"
                continue

            if durum in ("timeout", "iptal", "rate_limit", "hata") or not cevap:
                diger = diger_saglayici_kodu()
                diger_ad = "Gemini" if diger == "gemini" else "Groq"
                while True:
                    secim = self._ui_buton_sor(
                        f"İstek tamamlanamadı ({durum}).",
                        [
                            ("Yeniden Başlat (E)", "e", RENK_YESIL, "#FFFFFF", ["e", "enter"]),
                            (f"{diger_ad} Geç (G)", "g", RENK_VURGU, "#0B1120", ["g"]),
                            ("Model Değiştir (M)", "m", "#334155", RENK_YAZI, ["m"]),
                            ("Yeni Görev (Y)", "y", "#334155", RENK_YAZI, ["y"]),
                            ("Çıkış (Q)", "q", RENK_KIRMIZI, "#FFFFFF", ["q"]),
                        ],
                    )
                    if secim == "g":
                        if self._saglayiciya_gec(diger):
                            break
                        continue
                    if secim == "m":
                        if not self._ui_model_sec(AKTIF_SAGLAYICI, haric=SAGLAYICI_MODELLERI[AKTIF_SAGLAYICI]):
                            return "q"
                        break
                    if secim == "e":
                        break
                    if secim == "y":
                        return "yeni"
                    return "q"
                continue

            self._ui_yaz("ajan", f"[{saglayici_adi(AKTIF_SAGLAYICI)}]\n{cevap}")
            mesajlar.append({"role": "assistant", "content": cevap})
            log_yaz(f"AJAN ({AKTIF_SAGLAYICI})", cevap)

            komut = komut_ayikla(cevap)
            if komut:
                k_durum, neden, temiz_komut = komut_siniflandir(komut)
                if k_durum == "gecersiz":
                    ardisik_red += 1
                    self._ui_yaz("hata", f"[GEÇERSİZ KOMUT] {neden}")
                    if ardisik_red >= ARDISIK_RED_LIMITI:
                        yon = self._ui_metin_sor("Ajan geçersiz komut üretti. Yönlendirme yazın:")
                        if yon is None:
                            return "q"
                        ardisik_red = 0
                        ek = f" Kullanıcı notu: {yon}" if yon else ""
                    else:
                        ek = ""
                    mesajlar.append({"role": "user", "content": f"Komut reddedildi: {neden} Geçerli tek satır PowerShell komutu üret.{ek}"})
                    continue

                ardisik_red = 0
                if k_durum == "riskli":
                    self._ui_yaz("hata", f"[⚠ RİSKLİ / YETKİLİ KOMUT] {neden}")
                    self._ui_yaz("komut", f"KOMUT:\n{temiz_komut}")
                    secim = self._ui_buton_sor(
                        "⚠ Riskli/yetkili Windows komutu. Riski kabul edip çalıştırmak istiyor musunuz?",
                        [
                            ("⚠ Riski Kabul Ediyorum (R / E)", "e", RENK_AMBER, "#FFFFFF", ["r", "e"]),
                            ("✕ Hayır / İptal (H)", "h", "#334155", RENK_YAZI, ["h", "esc"]),
                            ("Çıkış (Q)", "q", RENK_KIRMIZI, "#FFFFFF", ["q"]),
                        ],
                    )
                else:
                    self._ui_yaz("komut", f"KOMUT:\n{temiz_komut}")
                    secim = self._ui_buton_sor(
                        "Bu teşhis komutu bilgisayarda çalıştırılsın mı?",
                        [
                            ("✓ Evet Çalıştır (E)", "e", RENK_YESIL, "#FFFFFF", ["e", "enter"]),
                            ("✕ Hayır / İptal (H)", "h", RENK_AMBER, "#FFFFFF", ["h", "esc"]),
                            ("Çıkış (Q)", "q", RENK_KIRMIZI, "#FFFFFF", ["q"]),
                        ],
                    )

                if secim == "q":
                    return "q"
                if secim == "h":
                    log_yaz("KOMUT İPTAL", temiz_komut)
                    yon = self._ui_metin_sor("İzin verilmedi. Ajana not (boş geçilebilir):")
                    if yon is None:
                        return "q"
                    mesajlar.append({"role": "user", "content": f"Bu komuta izin vermedim. {yon}".strip() + " Farklı bir teşhis/çözüm yolu dene."})
                    continue

                if k_durum == "riskli":
                    kayit_yedekle(temiz_komut)

                cikti = windows_komut_calistir(temiz_komut)
                log_yaz(f"ÇALIŞTIRILDI: {temiz_komut}", cikti[:EKRANA_MAX])
                self._ui_yaz("cikti", f"[Windows yanıtı]\n{cikti[:EKRANA_MAX]}")

                modele = cikti[:MODELE_GIDEN_MAX] + ("\n... (çıktının devamı kırpıldı)" if len(cikti) > MODELE_GIDEN_MAX else "")
                mesajlar.append({
                    "role": "user",
                    "content": f"Çalıştırılan komut: {temiz_komut}\nÇıktı:\n{modele}\n\nÇıktıyı teknik olarak yorumla. Sorun çözülmediyse bir sonraki adım için NEDEN ve KOMUT üret.",
                })
                continue

            if re.search(r"TAMAMLANDI\s*:", cevap, flags=re.IGNORECASE):
                secim = self._ui_buton_sor(
                    "Lütfen bilgisayarı kontrol edin. Sorun gerçekten düzeldi mi?",
                    [
                        ("✓ Evet Düzeldi (E)", "e", RENK_YESIL, "#FFFFFF", ["e", "enter"]),
                        ("✕ Düzelmedi (H)", "h", RENK_AMBER, "#FFFFFF", ["h"]),
                        ("Yeni Görev (Y)", "y", "#334155", RENK_YAZI, ["y"]),
                        ("Çıkış (Q)", "q", RENK_KIRMIZI, "#FFFFFF", ["q"]),
                    ],
                )
                if secim == "e":
                    log_yaz("KULLANICI ONAYI", "Sorun çözüldü.")
                    self._ui_yaz("basari", "Sorun çözüldü olarak kaydedildi.")
                    return "yeni"
                if secim == "y":
                    return "yeni"
                if secim == "q":
                    return "q"
                detay = self._ui_metin_sor("Ne eksik kaldı veya hangi hata devam ediyor?")
                if detay is None:
                    return "q"
                mesajlar.append({"role": "user", "content": f"Sorun DÜZELMEDİ. Durum: {detay}. Önceki yöntemi tekrarlama, farklı bir teşhis/onarım dene."})
                continue

            ek = self._ui_metin_sor("Ajana yanıtınız (boş = devam ettir):")
            if ek is None:
                return "q"
            mesajlar.append({"role": "user", "content": ek or "Devam et. Yanıtını NEDEN + KOMUT veya TAMAMLANDI biçiminde ver."})

    def _kapat(self):
        self.kapat_bayragi.set()
        if self.aktif_iptal_bayragi is not None:
            self.aktif_iptal_bayragi.set()
        if self.aktif_conn is not None:
            istek_durdur(self.aktif_conn)
        if self.beklenen_cevap_olayi is not None:
            self.beklenen_cevap_olayi.set()
        try:
            self.root.destroy()
        except Exception:
            pass

    def calistir(self):
        self.root.mainloop()


if __name__ == "__main__":
    WinAjanPenceresi().calistir()
