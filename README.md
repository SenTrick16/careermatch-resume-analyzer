# CareerMatch — AI Resume & Job Match Analyzer

Full-stack FastAPI + Google GenAI application that parses PDF, DOCX, and TXT resumes, evaluates alignment against a target job description, and returns a structured `0–100` match score with strengths, skill gaps, missing keywords, and actionable improvements.

[![CI](https://img.shields.io/github/actions/workflow/status/SenTrick16/careermatch-resume-analyzer/ci.yml?label=CI)](.github/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.12%2B-green)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-blue)](https://fastapi.tiangolo.com/)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

- **Live Demo:** http://careermatch-seven.duckdns.org/
- **Health & Cache Metrics:** http://careermatch-seven.duckdns.org/health
- **Interactive API Docs:** http://careermatch-seven.duckdns.org/docs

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

- **Bounded `O(1)` LRU + TTL Cache with Redis Fallback ([cache.py](cache.py)):** Uses `OrderedDict` + `threading.Lock` + monotonic TTL expiration (`O(1)` lookup, promotion, and eviction) with SHA-256 keys. Runs on Redis (`REDIS_URL`) in Docker Compose and automatically falls back to the in-memory LRU cache if Redis is unavailable.
- **Per-IP Sliding-Window Rate Limiter ([rate_limiter.py](rate_limiter.py)):** Bounds per-client request bursts using `deque` timestamps (`O(1)` amortized checks), honors `X-Forwarded-For` behind Nginx, and returns HTTP `429` with `Retry-After`.
- **Hardened File Parsing & Upload Validation ([resume_parser.py](resume_parser.py), [main.py](main.py)):** Enforces a `5 MB` max upload size (`413`), extension checks (`415`), magic-byte / archive validation (`%PDF-`, ZIP check for DOCX, binary null-byte check for TXT), encrypted PDF detection (`400`), and full-text extraction across DOCX paragraphs and tables.
- **Fault-Tolerant AI Client ([ai_analyzer.py](ai_analyzer.py)):** Built on the `google-genai` SDK (`v1beta` JSON output mode) with bounded exponential backoff on transient errors (`429`/`5xx`/timeouts) and automatic model fallback (`gemini-flash-lite-latest` → `gemini-3.1-flash-lite` → `gemini-flash-latest`).
- **Observability & Security:** Middleware emits `X-Process-Time-Ms` headers and structured latency logs; `/health` exposes cache hit-rate and backend stats; static routes explicitly serve only `index.html`, `style.css`, and `app.js` (`.env` and source files return `404`); CORS is configurable via `ALLOWED_ORIGINS`.

---

## Measured Performance Benchmarks

Measured against the live AWS EC2 deployment (`http://careermatch-seven.duckdns.org`, Nginx + FastAPI + Redis) using [`scripts/benchmark.py`](scripts/benchmark.py):

| Operation | Samples | Mean | p50 | p95 |
| --- | ---: | ---: | ---: | ---: |
| `GET /health` | 20 | 552.47 ms | 535.36 ms | 634.76 ms |
| `POST /upload-resume` (DOCX w/ table) | 10 | 882.25 ms | 825.02 ms | 1,395.49 ms |
| `POST /analyze` (cold AI call) | 1 | 7,559.21 ms | — | — |
| `POST /analyze` (Redis hit, end-to-end WAN) | 15 | 541.57 ms | 539.92 ms | 549.76 ms |
| `POST /analyze` (Redis hit, server-side) | 15 | 0.91 ms | 0.50 ms | 2.18 ms |

**Cache impact:** **92.84% end-to-end latency reduction** over WAN (`99.99%` server-side reduction from `6,982.77 ms` to `0.91 ms`) on repeat `(resume, job_description)` queries while eliminating redundant LLM API calls.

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

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt

cp .env.example .env
# Edit .env and set GEMINI_API_KEY=<your-google-ai-studio-key>

ruff check .
pytest -v
python main.py
# Open http://localhost:8000
```

Run the latency benchmark against any target URL:

```bash
python scripts/benchmark.py --base-url http://127.0.0.1:8000
```

---

## Deploy on AWS EC2 (Docker + Nginx + Redis)

1. Launch an **Ubuntu 24.04 LTS** Free Tier EC2 instance (`t3.micro`/`t2.micro`, Security Group: `SSH 22` from My IP, `HTTP 80` from `0.0.0.0/0`, default `8 GB gp3` EBS). Set an AWS Budget alert before launching and terminate the instance when finished.
2. Add 2 GB swap (prevents OOM during Docker builds on 1 GB RAM) and install Docker + Compose:

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

sudo apt-get update && sudo apt-get install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker $USER && newgrp docker
```

3. Clone, configure `.env`, and start the stack:

```bash
git clone https://github.com/SenTrick16/careermatch-resume-analyzer.git
cd careermatch-resume-analyzer
cp .env.example .env
nano .env   # Set GEMINI_API_KEY and ALLOWED_ORIGINS=http://<EC2_PUBLIC_IP>

docker compose up -d --build
docker compose ps
curl http://localhost/health
```

---

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE).
