FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/root/.cache/huggingface \
    SENTENCE_TRANSFORMERS_HOME=/root/.cache/huggingface \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app

# Minimal OS libs: curl for healthchecks/debugging, libgomp1 for faiss-cpu & torch OpenMP
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install CPU-only PyTorch first so sentence-transformers doesn't pull ~3GB of CUDA libs.
# Matches faiss-cpu and keeps the image fast & compatible with CPU hosts like Render.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

# Install Python dependencies before copying code so Docker caches this layer
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download all-MiniLM-L6-v2 into the image so local dev & Render deploys work offline/instantly
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"

# Install Node.js LTS & npm for frontend JS tooling (placed after Python/model layers to preserve cache)
COPY --from=node:22-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:22-slim /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -sf /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -sf /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

# Copy application source (used in standalone/production builds like Render)
COPY . .

EXPOSE 8000 8501 3000 5173

# Auto-detect common entrypoints for Render (using $PORT), or stay idle when developing before code exists.
# Update this CMD (or set dockerCommand in render.yaml) if your entrypoint differs.
CMD ["sh", "-c", "if [ -f main.py ]; then exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}; elif [ -f app/main.py ]; then exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}; elif [ -f src/main.py ]; then exec uvicorn src.main:app --host 0.0.0.0 --port ${PORT:-8000}; elif [ -f app.py ]; then exec streamlit run app.py --server.port ${PORT:-8501} --server.address 0.0.0.0 --server.headless true; else echo 'Assessment container ready (no main.py or app.py yet). Use docker exec to run commands.'; exec sleep infinity; fi"]
