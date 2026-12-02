# One container: the built UI + the API + SQLite. Works on Hugging Face Spaces (port 7860, user 1000),
# and on any host that runs a Dockerfile (set PORT to change the port).

# 1) Build the UI into static files.
FROM node:20-slim AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci
COPY ui/ ./
RUN npm run build

# 2) The API, which also serves the built UI.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PORT=7860
# Free hosts give a fraction of one CPU: one OCR thread avoids threads fighting over it.
ENV OCR_THREADS=1
# OpenCV (used by the local OCR) needs these system libraries.
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 user
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY --chown=user . .
COPY --from=ui --chown=user /ui/dist ./ui/dist
# History, uploads and caches live here. They reset when the container restarts (the seed history comes back).
RUN mkdir -p data/runtime && chown -R user /app/data
USER user
EXPOSE 7860
# Keys come from the host's secrets as environment variables (GEMINI_API_KEY); there is no .env in the image.
CMD ["sh", "-c", "exec python -m uvicorn app.api.main:app --host 0.0.0.0 --port ${PORT}"]
