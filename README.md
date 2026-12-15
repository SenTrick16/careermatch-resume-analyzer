# CareerMatch — AI Resume & Job Match Analyzer

Full-stack FastAPI + Google GenAI application that parses PDF, DOCX, and TXT resumes, evaluates alignment against a target job description, and returns a structured `0–100` match score with strengths, skill gaps, missing keywords, and actionable improvements.

[![CI](https://img.shields.io/github/actions/workflow/status/SenTrick16/careermatch-resume-analyzer/ci.yml?label=CI)](.github/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.12%2B-green)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-blue)](https://fastapi.tiangolo.com/)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

> **Live Demo:** `http://<your-ec2-public-ip-or-domain>` *(update once deployed)*  
> **Screenshot:** Add a screenshot at `docs/screenshot.png` and embed it here after deployment.

---

## Architecture

```mermaid
flowchart LR
    U[Browser / Client] -->|HTTP :80| N[Nginx Reverse Proxy<br/>5 MB max body]
    N -->|proxy_pass :8000| F[FastAPI App<br/>Timing Middleware]
    F --> RL[Per-IP Sliding-Window<br/>Rate Limiter]
    F --> P[ResumeParser<br/>PDF / DOCX / TXT]
    F --> C{AnalysisCache<br/>Redis + O(1) LRU/TTL Fallback}
    C -->|Cache Hit| F
    C -->|Cache Miss| AI[ResumeAnalyzer<br/>Google GenAI + Backoff & Fallback]
    AI --> G[Gemini API]
```

### Engineering Highlights

- **Bounded `O(1)` LRU + TTL Cache with Redis Fallback ([cache.py](cache.py)):** Uses `OrderedDict` + `threading.Lock` + monotonic TTL expiration (`O(1)` lookup, promotion, and eviction) with SHA-256 keys. When `REDIS_URL` is configured (as in Docker Compose), analyses are shared via Redis and automatically fall back to in-memory LRU if Redis is unreachable.
- **Per-IP Sliding-Window Rate Limiter ([rate_limiter.py](rate_limiter.py)):** Bounds per-client request bursts using `deque` timestamps (`O(1)` amortized checks), honors `X-Forwarded-For` behind Nginx, and returns HTTP `429` with `Retry-After`.
- **Hardened File Parsing & Upload Validation ([resume_parser.py](resume_parser.py), [main.py](main.py)):** Enforces a `5 MB` max upload size (`413`), extension checks (`415`), magic-byte / archive validation (`%PDF-`, ZIP check for DOCX, binary null-byte check for TXT), encrypted PDF detection (`400`), and full-text extraction across DOCX paragraphs and tables.
- **Fault-Tolerant AI Client ([ai_analyzer.py](ai_analyzer.py)):** Built on the `google-genai` SDK (`v1beta` JSON output mode) with bounded exponential backoff on transient errors (`429`/`5xx`/timeouts) and automatic model fallback (`gemini-flash-lite-latest` → `gemini-3.1-flash-lite` → `gemini-flash-latest`).
- **Observability & Security:** Middleware emits `X-Process-Time-Ms` headers and structured latency logs; `/health` exposes cache hit-rate and backend stats; static routes explicitly serve only `index.html`, `style.css`, and `app.js` (`.env` and source files are never exposed); CORS is configurable via `ALLOWED_ORIGINS`.

---

## Measured Performance Benchmarks

Measured locally using [`scripts/benchmark.py`](scripts/benchmark.py) against Uvicorn + Gemini API (`2026-12-16`):

| Operation | Samples | Mean | p50 | p95 |
| --- | ---: | ---: | ---: | ---: |
| `GET /health` | 20 | 12.79 ms | 6.53 ms | 28.31 ms |
| `POST /upload-resume` (DOCX w/ table) | 10 | 33.88 ms | 32.78 ms | 51.21 ms |
| `POST /analyze` (cold AI call) | 1 | 6,215.20 ms | — | — |
| `POST /analyze` (cache hit, end-to-end) | 15 | 8.05 ms | 3.59 ms | 25.40 ms |
| `POST /analyze` (cache hit, server-side) | 15 | 0.04 ms | 0.04 ms | 0.05 ms |

**Cache impact:** **99.87% end-to-end latency reduction** on repeat `(resume, job_description)` queries while eliminating redundant LLM API calls.

---

## Project Structure

```text
careermatch-resume-analyzer/
├── main.py                  # FastAPI routes, middleware, upload limits, explicit static serving
├── ai_analyzer.py           # Google GenAI client, retries/backoff, model fallback, JSON validation
├── resume_parser.py         # PDF, DOCX (paragraphs + tables), and TXT extraction & validation
├── cache.py                 # Thread-safe O(1) LRU+TTL cache with optional Redis backend
├── rate_limiter.py          # Per-IP sliding-window rate limiter
├── index.html               # Frontend UI
├── style.css                # Responsive dark-mode styles
├── app.js                   # Frontend upload, analysis, latency display, export actions
├── tests/                   # Pytest unit & FastAPI integration suite (23 tests)
├── scripts/benchmark.py     # Reproducible endpoint latency benchmark
├── nginx/default.conf       # Nginx reverse proxy configuration (port 80 -> app:8000)
├── Dockerfile               # Production container image (python:3.12-slim, non-root)
├── docker-compose.yml       # Nginx + FastAPI + Redis stack
├── .dockerignore
├── .github/workflows/ci.yml # Ruff lint + pytest CI on push/PR
├── requirements.txt         # Production Python dependencies
├── requirements-dev.txt     # Dev/CI dependencies (pytest, httpx, ruff)
├── pyproject.toml           # Pytest & Ruff configuration
└── .env.example             # Environment variable template
```

---

## Local Development & Testing

### 1. Install Dependencies

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env and set GEMINI_API_KEY=<your-google-ai-studio-key>
```

### 3. Run Linter & Tests

```bash
ruff check .
pytest -v
```

### 4. Run the Server

```bash
python main.py
# Open http://localhost:8000
```

### 5. Run the Latency Benchmark (Optional)

```bash
python scripts/benchmark.py --base-url http://127.0.0.1:8000
```

---

## Free Deployment (No Credit Card Required)

### Option 1: Render (Free Docker Web Service — Recommended for GitHub Auto-Deploy)
- **Cost:** \$0/month, **no credit card required** (`512 MB` RAM; sleeps after 15 min idle, wakes on request).
1. Push this repo to GitHub (`git push origin main`).
2. Sign in to [Render](https://render.com) with GitHub → **New + → Web Service**.
3. Select your repository and choose **Docker** as the runtime and **Free** as the instance type.
4. Add environment variable `GEMINI_API_KEY` (and optional `ALLOWED_ORIGINS=*`).
5. Click **Create Web Service** — `Dockerfile` automatically binds to Render's injected `$PORT`.

### Option 2: Hugging Face Spaces (Free 16 GB RAM Docker Space)
- **Cost:** \$0/month, **no credit card required** (`2 vCPU`, `16 GB RAM`, always-free CPU Basic).
1. Create a free Space at [huggingface.co/spaces](https://huggingface.co/spaces) → choose **Docker (Blank)**.
2. Push your files and add this YAML header at the top of the Space's `README.md`:
   ```yaml
   ---
   title: CareerMatch Resume Analyzer
   sdk: docker
   app_port: 8000
   ---
   ```
3. In the Space's **Settings → Variables and secrets**, add `GEMINI_API_KEY` as a secret.

---

## Deploy on AWS EC2 (Docker + Nginx + Redis — Requires Card Verification)

### 1. Protect Your Wallet First
- Open **AWS Billing & Cost Management → Budgets** and create a **Zero-Spend / \$5 Billing Alert** before launching EC2.

### 2. Launch & Secure an EC2 Instance
- Launch an **Ubuntu 24.04 LTS** `t3.micro` instance.
- Configure the **Security Group**:
  - `SSH (22)`: **My IP** only
  - `HTTP (80)`: `0.0.0.0/0`
  - `HTTPS (443)`: `0.0.0.0/0` *(if attaching a domain + TLS via Certbot)*

### 3. Add Swap & Install Docker on Ubuntu

```bash
# Add 2 GB swap so Docker builds never OOM on t3.micro (1 GB RAM)
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# Install Docker & Docker Compose plugin
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker $USER
newgrp docker
```

### 4. Clone, Configure `.env`, and Start the Stack

```bash
git clone https://github.com/SenTrick16/careermatch-resume-analyzer.git
cd careermatch-resume-analyzer
cp .env.example .env
nano .env   # Set GEMINI_API_KEY and ALLOWED_ORIGINS=http://<EC2_PUBLIC_IP>

docker compose up -d --build
docker compose ps
curl http://localhost/health
```

*(Single-container alternative without Compose: `docker build -t careermatch . && docker run -d -p 80:8000 --env-file .env careermatch`)*

### 5. Clean Up When Done
- Once you capture your live screenshots and demo links, **stop or terminate** the EC2 instance in the AWS Console to avoid ongoing charges.

---

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE).
