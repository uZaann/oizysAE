---
title: oizysAE
emoji: ⚡
colorFrom: blue
colorTo: green
sdk: docker
pinned: false
---

<div align="center">

```
 ██████╗ ██╗███████╗██╗   ██╗███████╗ █████╗ ███████╗
██╔═══██╗██║╚══███╔╝╚██╗ ██╔╝██╔════╝██╔══██╗██╔════╝
██║   ██║██║  ███╔╝  ╚████╔╝ ███████╗███████║█████╗
██║   ██║██║ ███╔╝    ╚██╔╝  ╚════██║██╔══██║██╔══╝
╚██████╔╝██║███████╗   ██║   ███████║██║  ██║███████╗
 ╚═════╝ ╚═╝╚══════╝   ╚═╝   ╚══════╝╚═╝  ╚═╝╚══════╝
```

### **Coding Intelligence Module — AERIS Nexus**

*"Code. Execute. Evolve."*

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![License](https://img.shields.io/badge/License-MIT-00D4FF?style=flat-square)](LICENSE)
[![AERIS Nexus](https://img.shields.io/badge/AERIS-Nexus-00FF88?style=flat-square)](https://github.com/zann07)
[![Made by Zann](https://img.shields.io/badge/Built%20by-Zann-cba6f7?style=flat-square)](https://github.com/zann07)

</div>

---

## Apa itu oizysAE?

**oizysAE** adalah AI coding assistant berbasis multi-model yang dirancang untuk menghasilkan kode **production-grade, exhaustive, dan benar-benar original** — bukan template, bukan boilerplate.

Dibangun oleh **Zann** (Fauzan), siswa SMK yang merancang dan membangun seluruh ekosistem AERIS Nexus dari nol. oizysAE adalah modul pertama yang aktif dari ekosistem tersebut — coding intelligence yang berpikir seperti principal engineer, bukan chatbot.

> Bukan wrapper biasa. Ini sistem dengan arsitektur, fitur, dan kepribadian yang dirancang dengan intention.

---

## AERIS Nexus Ecosystem

oizysAE adalah bagian dari **AERIS Nexus** — payung untuk semua modul engineering yang dibangun Zann:

```
AERIS Nexus
├── oizysAE      ← (ini) Coding Intelligence — AI agent untuk coding
├── heliosAE     ← OS Control via gesture, eye tracking, voice & HCI
├── nixAE        ← Tools Arsenal — koleksi dev tools yang powerful
└── ...          ← modul-modul lain sedang dikembangkan
```

---

## Fitur Unggulan

### ⚡ Anti-Duplicate Engine
Fitur paling krusial yang dirancang Zann ke dalam oizysAE.

Setiap output dicek secara semantik menggunakan **vector embedding (Gemini text-embedding-004)** terhadap seluruh riwayat sesi dan global history. Kalau output terlalu mirip dengan yang pernah dibuat, oizysAE akan approach masalah dari sudut berbeda, arsitektur berbeda, atau level yang lebih dalam.

**Kenapa ada fitur ini?** Karena Zann menolak memberikan user kode daur ulang. Setiap output harus purpose-built, bukan repackaged.

```
Threshold similarity : 0.75 (cosine)
Embedding model      : gemini-text-embedding-004
Scope                : per-session + global
```

---

### 🔄 Auto-Fallback dengan Live Notification

Saat satu model kena rate limit, sistem **tidak diam** — oizysAE langsung:

1. Mendeteksi error 429/503
2. Memilih model berikutnya dari fallback chain
3. **Menginformasikan user secara langsung** lewat pesan sistem di chat
4. Melanjutkan response tanpa interupsi

Notifikasi berisi:
- Model yang exhausted + limit-nya (RPM/RPD)
- Model pengganti + specialtynya
- Estimasi waktu recovery model lama
- Visualisasi fallback chain

**Fallback chain (urutan prioritas):**
```
gemini-2.5-pro → groq-deepseek-r1 → groq-llama-3.3
               → gemini-2.5-flash → qwen-coder-32b
               → gemini-2.5-flash-lite
```

---

### 🧠 6 Model, 3 Provider, Auto-Routing

| Model | Provider | Tier | Kekuatan | RPM | RPD |
|-------|----------|------|----------|-----|-----|
| Gemini 2.5 Pro | Google AI Studio | Primary | Complex reasoning, full-stack, architecture | 5 | 100 |
| Gemini 2.5 Flash | Google AI Studio | Secondary | Fast, refactor, explain, medium tasks | 10 | 250 |
| Gemini Flash-Lite | Google AI Studio | Fast | Quick answers, syntax help | 15 | 1000 |
| Qwen 2.5 Coder 32B | OpenRouter | Coding | Pure coding specialist, algorithms | 20 | 500 |
| Llama 3.3 70B | Groq | Speed | Ultra-fast, general coding | 30 | 14400 |
| DeepSeek R1 | Groq | Reasoning | Deep reasoning, math-heavy code | 30 | 14400 |

Setiap **mode** otomatis di-route ke model yang paling cocok:

```python
MODE_ROUTING = {
    "generate":  "gemini-2.5-pro",    # kode dari nol
    "debug":     "gemini-2.5-pro",    # diagnosis bug
    "review":    "qwen-coder-32b",    # code review
    "refactor":  "qwen-coder-32b",    # refaktor
    "explain":   "gemini-2.5-flash",  # penjelasan
    "architect": "gemini-2.5-pro",    # system design
}
```

---

### 📡 Real-Time Streaming

Setiap response di-stream token per token — user melihat kode muncul secara live, bukan menunggu response penuh.

- Streaming SSE (Server-Sent Events) dari semua provider
- Thinking animation saat menunggu chunk pertama
- Live markdown + syntax highlighting selama streaming
- Cursor animasi yang mengikuti akhir teks

---

### 🎭 6 Mode Spesialis

Setiap mode mengubah cara oizysAE berpikir dan menyusun output:

| Mode | Ikon | Kegunaan |
|------|------|----------|
| `generate` | `⌥` | Generate kode production-grade dari deskripsi |
| `debug` | `⚠` | Diagnosis bug: lokasi → root cause → fix → prevention → test |
| `review` | `◎` | Code review exhaustif: correctness, security, Big-O, arsitektur |
| `refactor` | `↺` | Refaktor dengan penjelasan tiap perubahan signifikan |
| `explain` | `◈` | Penjelasan mendalam: algoritma, complexity, gotchas, improvement |
| `architect` | `⬡` | Full system design: ASCII diagram, data model, API contract |

---

### 🗄️ Persistent Session Memory

Riwayat percakapan disimpan per sesi menggunakan database yang dipilih otomatis:

- **Cloud**: [Turso](https://turso.tech) (libSQL) — persistent across deploys
- **Lokal/fallback**: SQLite di `/tmp` — otomatis tanpa setup

```
Tidak perlu konfigurasi apapun untuk local dev.
Set TURSO_DATABASE_URL + TURSO_AUTH_TOKEN untuk persistent storage di cloud.
```

---

### 🎨 3 Tema UI

| Tema | Deskripsi |
|------|-----------|
| `Dark` | Default dark mode dengan aksen cyan/green |
| `Light` | Clean light mode |
| `Coding </>` | VSCode-inspired — matrix rain background, scanline overlay, terminal aesthetics |

Tema tersimpan di localStorage, persist antar sesi.

---

### ⌨️ Keyboard Shortcuts

| Shortcut | Aksi |
|----------|------|
| `Ctrl + K` | Sesi baru |
| `Ctrl + /` | Focus ke input |
| `Ctrl + E` | Export chat sebagai Markdown |
| `Ctrl + R` | Retry prompt terakhir |
| `Ctrl + T` | Ganti tema |
| `Ctrl + ?` | Tampilkan semua shortcuts |
| `Enter` | Kirim pesan |
| `Shift + Enter` | Newline di input |

---

### 🔧 Fitur Tambahan

- **Per-message model tag** — setiap response menampilkan model yang digunakan
- **Code block copy** — tombol copy dengan label bahasa di tiap blok kode
- **File path detection** — path file otomatis terdeteksi dari komentar pertama di kode
- **Token estimator** — estimasi token dari input realtime
- **Character counter** — counter karakter dengan color warning di input
- **Auto session naming** — nama sesi otomatis dari prompt pertama
- **Export chat** — download riwayat chat dalam format Markdown
- **Anti-dupe stats** — counter checks & caught di sidebar

---

## Tech Stack

```
Backend
├── Python 3.11
├── FastAPI + Uvicorn (async, streaming)
├── httpx (async HTTP client)
├── libsql-client (Turso) + SQLite fallback
└── python-dotenv

Frontend
├── Vanilla JS (no framework, zero dependencies)
├── marked.js (Markdown rendering)
├── highlight.js (syntax highlighting)
└── CSS custom properties + 3 theme system

AI Providers
├── Google AI Studio (Gemini 2.5 Pro/Flash/Flash-Lite)
├── Groq (Llama 3.3 70B, DeepSeek R1)
└── OpenRouter (Qwen 2.5 Coder 32B)
```

---

## Struktur Project

```
oizysAE/
├── backend/
│   ├── main.py          # FastAPI app entry point, static file serving
│   ├── agent.py         # Multi-provider engine, model registry, streaming, fallback
│   ├── routes.py        # API endpoints (/chat, /chat/stream, /sessions, /models)
│   ├── anti_dupe.py     # Anti-duplicate engine (vector embedding + cosine similarity)
│   ├── database.py      # Turso/SQLite unified layer, session & message persistence
│   └── requirements.txt
├── frontend/
│   ├── index.html       # Single-page app shell
│   ├── app.js           # UI logic, streaming, themes, shortcuts, model switching
│   └── style.css        # 3-theme system, animations, VSCode aesthetics
├── .env.example         # Template environment variables
├── Dockerfile           # Container build
├── Procfile             # Heroku/Koyeb process config
├── render.yaml          # Render deploy config
├── run.sh               # Local dev (Linux/Mac)
├── run.bat              # Local dev (Windows)
└── DEPLOY.md            # Panduan deploy lengkap
```

---

## Cara Pakai

### Local Development

**1. Clone repo**
```bash
git clone https://github.com/zann07/oizysAE.git
cd oizysAE
```

**2. Setup environment**
```bash
cp .env.example .env
# Edit .env dengan API keys kamu
```

**3. Isi API Keys di `.env`**
```env
GEMINI_API_KEY=your_gemini_key_here
GROQ_API_KEY=your_groq_key_here
OPENROUTER_API_KEY=your_openrouter_key_here
```

> **Tidak wajib isi semua.** oizysAE akan skip provider yang tidak dikonfigurasi dan otomatis fallback ke yang tersedia.

**4. Jalankan**

Windows:
```bash
run.bat
```

Linux / Mac:
```bash
chmod +x run.sh && ./run.sh
```

Manual:
```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

**5. Buka browser**
```
http://localhost:8000
```

---

### Cara Dapat API Keys (Gratis)

| Provider | Link | Notes |
|----------|------|-------|
| Gemini | [aistudio.google.com](https://aistudio.google.com) | Free tier tersedia |
| Groq | [console.groq.com](https://console.groq.com) | Free, sangat cepat |
| OpenRouter | [openrouter.ai](https://openrouter.ai) | Free credits untuk model tertentu |

---

### Deploy ke Cloud

Lihat **[DEPLOY.md](DEPLOY.md)** untuk panduan deploy lengkap ke:
- **Koyeb** (gratis, no sleep)
- **Render**
- **HuggingFace Spaces**

---

## API Endpoints

```
GET  /api/health                     → Status server + provider availability
GET  /api/models                     → Daftar semua model + metadata
GET  /api/providers                  → Status konfigurasi provider
GET  /api/sessions                   → List semua sesi
POST /api/sessions                   → Buat sesi baru
DEL  /api/sessions/{id}              → Hapus sesi
GET  /api/sessions/{id}/messages     → Riwayat pesan sesi
POST /api/chat                       → Chat (non-streaming)
POST /api/chat/stream                → Chat (streaming SSE)
```

**Contoh request:**
```bash
curl -X POST http://localhost:8000/api/chat/stream \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Build a JWT auth middleware in Express.js",
    "mode": "generate",
    "language": "JS/TS",
    "model": "auto"
  }'
```

---

## Environment Variables

| Variable | Wajib | Keterangan |
|----------|-------|------------|
| `GEMINI_API_KEY` | ✱ salah satu | Google AI Studio API key |
| `GROQ_API_KEY` | ✱ salah satu | Groq Console API key |
| `OPENROUTER_API_KEY` | ✱ salah satu | OpenRouter API key |
| `TURSO_DATABASE_URL` | Opsional | libSQL URL untuk persistent storage |
| `TURSO_AUTH_TOKEN` | Opsional | Turso auth token |
| `DEFAULT_MODEL` | Opsional | Default: `gemini-2.5-pro` |
| `ANTI_DUPE_THRESHOLD` | Opsional | Default: `0.75` (0.0–1.0) |

> Minimal satu API key harus diisi. Semakin banyak provider dikonfigurasi, semakin robust fallback-nya.

---

## Tentang Pembuatnya

**oizysAE** direncanakan, dirancang arsitekturnya, dan dibangun oleh **Zann** — , seorang pelajar dengan ketertarikan mendalam di dunia coding, AI, dan software engineering.

AERIS Nexus adalah ekosistem engineering pribadi milik Zann — tempat berkumpulnya semua modul yang ia bangun. Setiap modul punya peran spesifik, dibangun dengan intention, dan merupakan bagian dari sistem yang lebih besar.

> Self-taught. Self-driven. Building systems most engineers don't attempt in their first decade.

---

## License

MIT License — lihat [LICENSE](LICENSE) untuk detail.

---

<div align="center">

**AERIS Nexus** ·

*Built with intention by Zann*

</div>
