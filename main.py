<<<<<<< HEAD
import logging
import os
import tempfile
import time

from dotenv import load_dotenv
from fastapi import FastAPI, File, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel

from ai_analyzer import ResumeAnalyzer
from cache import AnalysisCache
from rate_limiter import SlidingWindowRateLimiter
from resume_parser import ResumeParser

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("careermatch")

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "5"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
MAX_RESUME_CHARS = 100_000
MAX_JOB_DESC_CHARS = 50_000

CACHE_MAX_SIZE = int(os.getenv("CACHE_MAX_SIZE", "256"))
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "3600"))
REDIS_URL = os.getenv("REDIS_URL", "").strip() or None
RATE_LIMIT_MAX_REQUESTS = int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "20"))
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))

raw_origins = os.getenv("ALLOWED_ORIGINS", "*")
allowed_origins = [o.strip() for o in raw_origins.split(",") if o.strip()] or ["*"]

# Initialize modules
parser = ResumeParser()
cache = AnalysisCache(
    max_size=CACHE_MAX_SIZE,
    ttl_seconds=CACHE_TTL_SECONDS,
    redis_url=REDIS_URL,
)
upload_limiter = SlidingWindowRateLimiter(
    max_requests=max(RATE_LIMIT_MAX_REQUESTS, 30),
    window_seconds=RATE_LIMIT_WINDOW_SECONDS,
)
analyze_limiter = SlidingWindowRateLimiter(
    max_requests=RATE_LIMIT_MAX_REQUESTS,
    window_seconds=RATE_LIMIT_WINDOW_SECONDS,
)
analyzer = None


def get_analyzer() -> ResumeAnalyzer:
    """Lazily initialize ResumeAnalyzer so the server can start without an API key."""
    global analyzer
    load_dotenv(override=True)
    if analyzer is None:
        analyzer = ResumeAnalyzer()
    return analyzer


def _get_client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _json_error(status_code: int, message: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"success": False, "error": message},
        headers=headers or {},
    )

=======
from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import tempfile
import os
from dotenv import load_dotenv

# Load environment variables FIRST
load_dotenv()

# Import custom modules
from resume_parser import ResumeParser
from ai_analyzer import ResumeAnalyzer

# Initialize modules
parser = ResumeParser()
analyzer = ResumeAnalyzer()
>>>>>>> b0ac677b10a67d498e2a4952613532606600aaf9

# Define request model
class AnalysisRequest(BaseModel):
    resume_text: str
    job_description: str

<<<<<<< HEAD

=======
>>>>>>> b0ac677b10a67d498e2a4952613532606600aaf9
# Create FastAPI app (ONLY ONCE)
app = FastAPI(title="Resume Job Match Scorer")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
<<<<<<< HEAD
    allow_origins=allowed_origins,
    allow_credentials=False if "*" in allowed_origins else True,
=======
    allow_origins=["*"],
    allow_credentials=True,
>>>>>>> b0ac677b10a67d498e2a4952613532606600aaf9
    allow_methods=["*"],
    allow_headers=["*"],
)

<<<<<<< HEAD

@app.middleware("http")
async def add_timing_header(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Process-Time-Ms"] = str(duration_ms)
    logger.info(
        "%s %s -> %s (%.2f ms)",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


=======
>>>>>>> b0ac677b10a67d498e2a4952613532606600aaf9
# ============ ROUTES ============

@app.get("/health")
def health_check():
<<<<<<< HEAD
    """Health check endpoint with cache metrics."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    has_key = bool(api_key) and api_key != "your_api_key_here_replace_with_yours"
    return {
        "status": "ok",
        "message": "Resume Scorer API is running",
        "gemini_configured": has_key,
        "max_upload_mb": MAX_UPLOAD_MB,
        "cache": cache.stats(),
    }


@app.post("/upload-resume")
async def upload_resume(request: Request, file: UploadFile = File(...)):
    """Upload, validate, and parse resume."""
    start = time.perf_counter()
    client_ip = _get_client_ip(request)
    allowed, retry_after = upload_limiter.allow(client_ip)
    if not allowed:
        return _json_error(
            429,
            f"Too many upload requests. Please retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )

    valid_extensions = ("pdf", "docx", "txt")
    filename = file.filename or ""
    if "." not in filename:
        return _json_error(
            415,
            f"Invalid file name. Supported formats: {', '.join(valid_extensions)}",
        )

    file_extension = filename.rsplit(".", 1)[-1].lower()
    if file_extension not in valid_extensions:
        return _json_error(
            415,
            f"Unsupported file type '.{file_extension}'. Supported: {', '.join(valid_extensions)}",
        )

    # Read at most MAX_UPLOAD_BYTES + 1 to enforce size limit without unbounded memory allocation
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) == 0:
        return _json_error(400, "Uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        return _json_error(
            413,
            f"File exceeds maximum allowed size of {MAX_UPLOAD_MB} MB.",
        )

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=f".{file_extension}") as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        resume_text = parser.parse_resume(tmp_path, file_extension)
        cleaned_text = parser.clean_text(resume_text)
        parse_ms = round((time.perf_counter() - start) * 1000, 2)

        return {
            "success": True,
            "resume_text": cleaned_text,
            "preview": cleaned_text[:2000],
            "full_length": len(cleaned_text),
            "parse_ms": parse_ms,
            "message": "Resume uploaded and parsed successfully",
        }
    except ValueError as exc:
        return _json_error(400, str(exc))
    except Exception as exc:
        logger.exception("Unexpected error parsing uploaded resume")
        return _json_error(500, f"Error parsing resume: {str(exc)}")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


@app.post("/analyze")
async def analyze_resume(request: Request, payload: AnalysisRequest):
    """Analyze resume vs job description with LRU+TTL caching and latency metrics."""
    total_start = time.perf_counter()
    client_ip = _get_client_ip(request)
    allowed, retry_after = analyze_limiter.allow(client_ip)
    if not allowed:
        return _json_error(
            429,
            f"Rate limit exceeded. Please retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )

    resume_text = payload.resume_text.strip()
    job_description = payload.job_description.strip()
    if not resume_text or not job_description:
        return _json_error(400, "Both resume text and job description are required.")
    if len(resume_text) > MAX_RESUME_CHARS or len(job_description) > MAX_JOB_DESC_CHARS:
        return _json_error(413, "Resume or job description exceeds maximum allowed length.")

    cache_key = cache.generate_key(resume_text, job_description)
    cached_result = cache.get(cache_key)
    if cached_result is not None:
        total_ms = round((time.perf_counter() - total_start) * 1000, 2)
        return {
            **cached_result,
            "cached": True,
            "ai_ms": 0.0,
            "total_ms": total_ms,
        }

    try:
        active_analyzer = get_analyzer()
    except ValueError as exc:
        return _json_error(503, str(exc))

    try:
        ai_start = time.perf_counter()
        result = active_analyzer.analyze_match(resume_text, job_description)
        ai_ms = round((time.perf_counter() - ai_start) * 1000, 2)
        total_ms = round((time.perf_counter() - total_start) * 1000, 2)

        if result.get("success"):
            cache.set(cache_key, result)
            return {
                **result,
                "cached": False,
                "ai_ms": ai_ms,
                "total_ms": total_ms,
            }

        return _json_error(502, result.get("error", "AI analysis failed."))
    except Exception as exc:
        logger.exception("Unexpected error during resume analysis")
        return _json_error(500, f"Error analyzing resume: {str(exc)}")


# Serve only explicit frontend files (never expose .env or source files)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


@app.get("/")
def serve_index():
    return FileResponse(os.path.join(BASE_DIR, "index.html"))


@app.get("/style.css")
def serve_css():
    return FileResponse(os.path.join(BASE_DIR, "style.css"), media_type="text/css")


@app.get("/app.js")
def serve_js():
    return FileResponse(os.path.join(BASE_DIR, "app.js"), media_type="application/javascript")


@app.get("/favicon.ico")
def serve_favicon():
    return Response(status_code=204)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
=======
    """Health check endpoint"""
    return {"status": "ok", "message": "Resume Scorer API is running"}

@app.post("/upload-resume")
async def upload_resume(file: UploadFile = File(...)):
    """Upload and parse resume"""
    try:
        # Validate file type
        valid_extensions = ['pdf', 'docx', 'doc', 'txt']
        file_extension = file.filename.split('.')[-1].lower()
        
        if file_extension not in valid_extensions:
            return {
                "success": False,
                "error": f"Invalid file type. Supported: {', '.join(valid_extensions)}"
            }
        
        # Create temp file
        with tempfile.NamedTemporaryFile(delete=False, suffix=f".{file_extension}") as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name
        
        try:
            # Parse resume
            resume_text = parser.parse_resume(tmp_path, file_extension)
            cleaned_text = parser.clean_text(resume_text)
            
            return {
                "success": True,
                "resume_text": cleaned_text[:2000],  # First 2000 chars for preview
                "full_length": len(cleaned_text),
                "message": "Resume uploaded and parsed successfully"
            }
        finally:
            # Clean up temp file
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
                
    except Exception as e:
        return {
            "success": False,
            "error": f"Error parsing resume: {str(e)}"
        }

@app.post("/analyze")
async def analyze_resume(request: AnalysisRequest):
    """Analyze resume vs job description"""
    try:
        result = analyzer.analyze_match(request.resume_text, request.job_description)
        return result
    except Exception as e:
        return {
            "success": False,
            "error": f"Error analyzing resume: {str(e)}"
        }

# Mount static files
app.mount("/", StaticFiles(directory=".", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
>>>>>>> b0ac677b10a67d498e2a4952613532606600aaf9
