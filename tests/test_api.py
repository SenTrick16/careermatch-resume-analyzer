import io
from unittest.mock import MagicMock, patch

import pytest
from docx import Document
from fastapi.testclient import TestClient

import main
from rate_limiter import SlidingWindowRateLimiter


@pytest.fixture(autouse=True)
def reset_app_state():
    main.cache.clear()
    main.analyzer = None
    main.upload_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)
    main.analyze_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)
    yield
    main.cache.clear()
    main.analyzer = None


client = TestClient(main.app)


def test_health_and_static_asset_boundaries():
    res = client.get("/health")
    assert res.status_code == 200
    assert "X-Process-Time-Ms" in res.headers
    body = res.json()
    assert body["status"] == "ok"
    assert "cache" in body

    for public_path in ("/", "/style.css", "/app.js"):
        assert client.get(public_path).status_code == 200

    for secret_path in ("/.env", "/main.py", "/ai_analyzer.py", "/requirements.txt"):
        assert client.get(secret_path).status_code == 404


def test_upload_resume_validation_and_parsing():
    # Unsupported extension -> 415
    res = client.post(
        "/upload-resume",
        files={"file": ("resume.doc", b"old-doc", "application/msword")},
    )
    assert res.status_code == 415
    assert res.json()["success"] is False

    # Empty file -> 400
    res = client.post(
        "/upload-resume",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert res.status_code == 400

    # Corrupt PDF -> 400
    res = client.post(
        "/upload-resume",
        files={"file": ("corrupt.pdf", b"bad-pdf-bytes", "application/pdf")},
    )
    assert res.status_code == 400

    # Oversized upload (> 5 MB) -> 413
    oversized = b"x" * (main.MAX_UPLOAD_BYTES + 1)
    res = client.post(
        "/upload-resume",
        files={"file": ("large.txt", oversized, "text/plain")},
    )
    assert res.status_code == 413

    # Valid DOCX with long content (verify no 2000-char truncation)
    buf = io.BytesIO()
    doc = Document()
    long_text = "Python FastAPI Distributed Systems Algorithms. " * 70
    doc.add_paragraph(long_text)
    doc.save(buf)
    res = client.post(
        "/upload-resume",
        files={
            "file": (
                "resume.docx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert len(data["resume_text"]) == data["full_length"] > 2000
    assert "parse_ms" in data


def test_analyze_validation_caching_and_rate_limit(monkeypatch):
    # Blank input -> 400
    res = client.post("/analyze", json={"resume_text": "  ", "job_description": "JD"})
    assert res.status_code == 400

    # Missing API key -> 503
    monkeypatch.setenv("GEMINI_API_KEY", "your_api_key_here_replace_with_yours")
    with patch("main.load_dotenv"):
        res = client.post(
            "/analyze",
            json={"resume_text": "Python dev", "job_description": "Backend Intern"},
        )
    assert res.status_code == 503
    assert "GEMINI_API_KEY" in res.json()["error"]

    # Mocked analyzer verifies cold vs cached hit + rate limit
    mock_analyzer = MagicMock()
    mock_analyzer.analyze_match.return_value = {
        "success": True,
        "analysis": {
            "match_score": 91,
            "score_explanation": "Great fit",
            "key_strengths": ["Python"],
            "key_gaps": ["None"],
            "missing_keywords": [],
            "improvement_suggestions": ["Apply now"],
        },
    }
    main.analyze_limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)

    with patch("main.get_analyzer", return_value=mock_analyzer):
        payload = {"resume_text": "Python FastAPI", "job_description": "Backend SDE Intern"}
        r1 = client.post("/analyze", json=payload)
        r2 = client.post("/analyze", json=payload)
        r3 = client.post("/analyze", json=payload)

    assert r1.status_code == 200 and r1.json()["cached"] is False
    assert r2.status_code == 200 and r2.json()["cached"] is True
    assert r2.json()["ai_ms"] == 0.0
    assert mock_analyzer.analyze_match.call_count == 1
    assert r3.status_code == 429
    assert "Retry-After" in r3.headers
