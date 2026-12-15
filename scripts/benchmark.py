"""Benchmark latency for /health, /upload-resume, and cold vs. cached /analyze."""

import argparse
import io
import statistics
import time

import requests
from docx import Document


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return ordered[idx]


def summarize(name: str, samples_ms: list[float]) -> None:
    mean_ms = statistics.mean(samples_ms)
    p50_ms = statistics.median(samples_ms)
    p95_ms = percentile(samples_ms, 95)
    print(
        f"{name:<22} n={len(samples_ms):<3} "
        f"mean={mean_ms:8.2f} ms  p50={p50_ms:8.2f} ms  p95={p95_ms:8.2f} ms"
    )


def build_sample_docx() -> bytes:
    buf = io.BytesIO()
    doc = Document()
    doc.add_paragraph("Alex Rivera - CS Undergrad (2028)")
    tbl = doc.add_table(rows=1, cols=2)
    tbl.cell(0, 0).text = "Skills"
    tbl.cell(0, 1).text = "Python, C++, FastAPI, Docker, Redis, Algorithms, Distributed Systems"
    doc.save(buf)
    return buf.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark CareerMatch endpoints")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Target server URL")
    parser.add_argument("--cached-runs", type=int, default=15, help="Cached /analyze iterations")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")

    # 1. /health
    health_ms = []
    for _ in range(20):
        t0 = time.perf_counter()
        r = requests.get(f"{base}/health", timeout=5)
        r.raise_for_status()
        health_ms.append((time.perf_counter() - t0) * 1000)

    # 2. /upload-resume (DOCX parsing)
    docx_bytes = build_sample_docx()
    upload_ms = []
    resume_text = ""
    for _ in range(10):
        t0 = time.perf_counter()
        r = requests.post(
            f"{base}/upload-resume",
            files={
                "file": (
                    "bench.docx",
                    docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
            timeout=10,
        )
        r.raise_for_status()
        upload_ms.append((time.perf_counter() - t0) * 1000)
        resume_text = r.json()["resume_text"]

    # 3. Cold vs Cached /analyze (unique job description suffix guarantees a cold miss first)
    unique_jd = (
        f"SDE Intern 2027: Python, C++, Data Structures, Distributed Systems, AWS. "
        f"[bench-{int(time.time())}]"
    )
    payload = {"resume_text": resume_text, "job_description": unique_jd}

    t0 = time.perf_counter()
    r_cold = requests.post(f"{base}/analyze", json=payload, timeout=30)
    r_cold.raise_for_status()
    cold_wall_ms = (time.perf_counter() - t0) * 1000
    cold_data = r_cold.json()
    assert cold_data["success"] is True and cold_data["cached"] is False

    cached_wall_ms = []
    cached_server_ms = []
    for _ in range(args.cached_runs):
        t0 = time.perf_counter()
        r_hit = requests.post(f"{base}/analyze", json=payload, timeout=10)
        r_hit.raise_for_status()
        cached_wall_ms.append((time.perf_counter() - t0) * 1000)
        hit_data = r_hit.json()
        assert hit_data["cached"] is True
        cached_server_ms.append(hit_data["total_ms"])

    print("\n=== CareerMatch Benchmark Results ===")
    summarize("GET /health", health_ms)
    summarize("POST /upload-resume", upload_ms)
    print(
        f"{'POST /analyze (cold)':<22} n=1   "
        f"wall={cold_wall_ms:8.2f} ms  server={cold_data['total_ms']:8.2f} ms  "
        f"ai={cold_data['ai_ms']:8.2f} ms"
    )
    summarize("POST /analyze (hit)", cached_wall_ms)
    summarize("  server-side hit", cached_server_ms)

    reduction = ((cold_wall_ms - statistics.mean(cached_wall_ms)) / cold_wall_ms) * 100
    print(f"\nCache end-to-end latency reduction: {reduction:.2f}%")


if __name__ == "__main__":
    main()
