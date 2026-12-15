<<<<<<< HEAD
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

## Deploy on AWS EC2 (Docker + Nginx + Redis)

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
=======
# CareerMatch - AI Resume Analyzer

Smart AI-powered resume analyzer that helps you optimize your resume for any job description.

[![Python](https://img.shields.io/badge/Python-3.8+-green)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Modern-blue)](https://fastapi.tiangolo.com/)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

## ✨ Features

- 📄 **Resume Parsing** - Upload PDF, DOCX, or TXT files
- 🤖 **AI Analysis** - Google Gemini AI analyzes your resume
- 📊 **Match Score** - 0-100 score showing how well you match the job
- 💡 **Smart Feedback** - Strengths, gaps, missing keywords, improvement tips
- 🎨 **Modern UI** - Beautiful dark mode interface, fully responsive
- ⚡ **Fast** - Results in 5-10 seconds

## 🚀 Quick Start

### Prerequisites
- Python 3.8+
- Google Gemini API Key

### Installation

1. **Clone the repository**
```bash
git clone https://github.com/yourname/careermatch-resume-analyzer.git
cd careermatch-resume-analyzer
```

2. **Install dependencies**
```bash
pip install -r requirements.txt
```

3. **Set up environment**
```bash
# Create .env file
cp .env.example .env
# Edit .env and add your Google Gemini API key
```

4. **Get API Key**
- Go to https://aistudio.google.com/app/apikeys
- Create/copy your API key
- Paste in .env file

5. **Run the app**
```bash
python main.py
```

6. **Open in browser**
   http://localhost:8000


   ## 📖 How to Use

1. Upload your resume (PDF, DOCX, or TXT)
2. Paste the job description
3. Click "Analyze Match"
4. Review the results:
   - **Match Score**: 0-100 percentage
   - **Key Strengths**: What you're good at
   - **Areas to Develop**: Skills you need to add
   - **Missing Keywords**: Important terms to include
   - **How to Improve**: Specific suggestions

## 🏗️ Project Structure
  careermatch/
├── index.html          # Frontend HTML
├── style.css           # Frontend CSS (dark mode)
├── app.js              # Frontend JavaScript
├── main.py             # FastAPI server
├── ai_analyzer.py      # Gemini AI integration
├── resume_parser.py    # PDF/DOCX/TXT parsing
├── cache.py            # Result caching
├── requirements.txt    # Python dependencies
├── .env.example        # Example env variables
├── .gitignore          # Git ignore rules
├── LICENSE             # MIT License
└── README.md           # This file

## 🛠️ Tech Stack

- **Backend**: Python, FastAPI, Uvicorn
- **Frontend**: HTML5, CSS3, Vanilla JavaScript
- **AI**: Google Gemini 2.5 Flash API
- **File Parsing**: PyPDF2, python-docx
- **Icons**: Font Awesome 6.4.0

## 🎨 Features Highlight

### Dark Mode
- Eye-friendly dark theme
- Soft pastel colors (sage blue, green, taupe)
- Perfect for long work sessions

### Responsive Design
- Works on desktop, tablet, mobile
- Touch-friendly interface
- Fast loading

### Professional Code
- Clean architecture
- Comprehensive error handling
- Well-documented
- Production-ready

## 🔐 Security

- API keys stored in .env (not committed)
- No sensitive data exposed
- Input validation at every step
- Secure error messages

## 📈 Example Usage

**Input:**
Resume: Python developer, 3 years experience, REST APIs, Flask
Job: Senior Python Developer, 5+ years, FastAPI, Docker, Kubernetes

**Output:**
Match Score: 68/100 (Good)

✓ Strengths: Python skills, API experience
⚠ Gaps: Need more years of experience
💡 Missing: FastAPI, Docker, Kubernetes
→ Improve: Learn FastAPI and containerization

## 📄 Requirements

See `requirements.txt` for all dependencies:
fastapi
uvicorn
python-dotenv
google-generativeai
PyPDF2
python-docx
pydantic
aiofiles

## 🚀 Deployment

### Local Development
```bash
python main.py
# http://localhost:8000
```

### Production Options
- Heroku
- Railway
- Render
- AWS
- Google Cloud
- DigitalOcean

## 🐛 Troubleshooting

**"API key not found"**
- Check .env file exists
- Verify GEMINI_API_KEY is set
- Restart application

**"File upload fails"**
- Check file size
- Verify PDF/DOCX/TXT format
- Check browser console (F12)

**"Results show error"**
- Check API key is valid
- Check backend logs
- Verify network connection

## 📚 Documentation

For more details, see:
- [Setup Guide](./GITHUB_UPLOAD_GUIDE.md)
- [Architecture](./ARCHITECTURE_AND_DATAFLOW.md)
- [UI Design](./MODERN_UI_REFERENCE.md)

## 🤝 Contributing

Contributions welcome! Please:
1. Fork the repository
2. Create feature branch
3. Commit changes
4. Push and create pull request

## 📄 License

This project is licensed under the MIT License - see [LICENSE](LICENSE) file.

## 📞 Contact

- GitHub: github.com/SenTrick16/careermatch-resume-analyzer
- Email: your.email@example.com
- LinkedIn: linkedin.com/in/yourname

## 🎉 Acknowledgments

- Google Gemini API
- FastAPI Framework
- Open source community

---

⭐ **If you find this helpful, please star the repository!**

Made with ❤️ for career optimization
>>>>>>> b0ac677b10a67d498e2a4952613532606600aaf9
