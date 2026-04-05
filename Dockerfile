# HuggingFace Spaces — oizysAE
# Port wajib 7860 untuk HF Spaces

FROM python:3.11-slim

# Non-root user (required by HF Spaces)
RUN useradd -m -u 1000 user
USER user
ENV PATH="/home/user/.local/bin:$PATH"

WORKDIR /app

# Install dependencies
COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --upgrade -r requirements.txt

# Copy semua file
COPY --chown=user . .

# HuggingFace Spaces hanya bisa tulis ke /tmp
ENV HF_HOME=/tmp/hf_cache

# Jalankan dari folder backend, port 7860 wajib untuk HF Spaces
CMD ["sh", "-c", "cd backend && uvicorn main:app --host 0.0.0.0 --port 7860"]
