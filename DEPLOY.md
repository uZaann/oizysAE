# Deploy oizysAE ke Koyeb (Free, No Sleep)

## Persiapan: Push ke GitHub

```bash
# Di folder oizysAE_fixed/
git init
git add .
git commit -m "oizysAE v1.0.0 — initial deploy"

# Buat repo baru di github.com lalu:
git remote add origin https://github.com/USERNAME/oizysAE.git
git branch -M main
git push -u origin main
```

> ✅ `.env` sudah di `.gitignore` — API keys TIDAK akan ter-push ke GitHub  
> ✅ Hanya source code yang terupload, keys aman

---

## Deploy ke Koyeb

### 1. Buat akun di [koyeb.com](https://koyeb.com)
Gratis, tidak perlu kartu kredit.

### 2. Create App
- Dashboard → **Create App** → **GitHub**
- Pilih repo `oizysAE`
- Branch: `main`

### 3. Konfigurasi Build & Run

| Setting | Value |
|---------|-------|
| **Builder** | `Buildpack` |
| **Build command** | `pip install -r requirements.txt` |
| **Run command** | `cd backend && uvicorn main:app --host 0.0.0.0 --port $PORT` |
| **Port** | `8000` |

### 4. Environment Variables

Klik **Add Variable** dan tambahkan satu per satu:

| Key | Value |
|-----|-------|
| `GEMINI_API_KEY` | key dari [aistudio.google.com](https://aistudio.google.com) |
| `GROQ_API_KEY` | key dari [console.groq.com](https://console.groq.com) |
| `OPENROUTER_API_KEY` | key dari [openrouter.ai](https://openrouter.ai) |

### 5. Deploy
Klik **Deploy** — tunggu 2-3 menit build selesai.  
App tersedia di: `https://your-app-xxxxx.koyeb.app`

---

## Catatan Penting

| Hal | Detail |
|-----|--------|
| **Database** | SQLite di `/tmp` — reset setiap redeploy (riwayat chat hilang) |
| **Auto-deploy** | Setiap `git push` ke `main` → Koyeb auto-rebuild |
| **Logs** | Koyeb Dashboard → App → Logs |
| **Cold start** | Pertama buka mungkin 10-20 detik |

---

## Local Dev (tetap bisa)

```bash
# Windows
run.bat

# Mac/Linux
./run.sh
```

App lokal: `http://localhost:8000`
