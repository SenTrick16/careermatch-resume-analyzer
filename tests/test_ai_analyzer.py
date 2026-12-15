import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from ai_analyzer import ResumeAnalyzer


def _valid_payload(**overrides):
    data = {
        "match_score": 84,
        "score_explanation": "Strong alignment with core backend requirements.",
        "key_strengths": ["Python", "FastAPI"],
        "key_gaps": ["Kubernetes"],
        "missing_keywords": ["Kubernetes", "AWS"],
        "improvement_suggestions": ["Add Docker/K8s deployment details"],
    }
    data.update(overrides)
    return data


def test_init_requires_non_placeholder_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        ResumeAnalyzer()

    monkeypatch.setenv("GEMINI_API_KEY", "your_api_key_here_replace_with_yours")
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        ResumeAnalyzer()


def test_analyze_normalizes_score_and_strips_fences(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    payload = _valid_payload(match_score="105%")
    fenced = f"```json\n{json.dumps(payload)}\n```"

    with patch("ai_analyzer.genai.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = SimpleNamespace(text=fenced)
        mock_client_cls.return_value = mock_client

        analyzer = ResumeAnalyzer()
        result = analyzer.analyze_match("Python dev", "Senior Python dev")

    assert result["success"] is True
    assert result["analysis"]["match_score"] == 100


def test_analyze_missing_field_returns_error(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    incomplete = _valid_payload()
    del incomplete["key_gaps"]

    with patch("ai_analyzer.genai.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = SimpleNamespace(
            text=json.dumps(incomplete)
        )
        mock_client_cls.return_value = mock_client

        analyzer = ResumeAnalyzer()
        result = analyzer.analyze_match("Python dev", "Senior Python dev")

    assert result["success"] is False
    assert "key_gaps" in result["error"]


def test_analyze_model_404_fallback_and_transient_retry(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    calls = []

    def fake_generate(model, contents, config):
        calls.append(model)
        if len(calls) == 1:
            raise RuntimeError("404 NOT_FOUND model unavailable")
        if len(calls) == 2:
            raise RuntimeError("503 Service Unavailable")
        return SimpleNamespace(text=json.dumps(_valid_payload(match_score=77)))

    with patch("ai_analyzer.genai.Client") as mock_client_cls, patch("ai_analyzer.time.sleep"):
        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = fake_generate
        mock_client_cls.return_value = mock_client

        analyzer = ResumeAnalyzer(max_retries=2, base_backoff_seconds=0.01)
        result = analyzer.analyze_match("Python dev", "Backend Intern")

    assert result["success"] is True
    assert result["analysis"]["match_score"] == 77
    assert calls[0] == "gemini-flash-lite-latest"
    assert calls[1] == "gemini-3.1-flash-lite"
    assert calls[2] == "gemini-3.1-flash-lite"


def test_analyze_falls_back_to_next_model_after_transient_exhaustion(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    calls = []

    def fake_generate(model, contents, config):
        calls.append(model)
        if model == "gemini-flash-lite-latest":
            raise RuntimeError("503 Service Unavailable")
        return SimpleNamespace(text=json.dumps(_valid_payload(match_score=82)))

    with patch("ai_analyzer.genai.Client") as mock_client_cls, patch("ai_analyzer.time.sleep"):
        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = fake_generate
        mock_client_cls.return_value = mock_client

        analyzer = ResumeAnalyzer(max_retries=1, base_backoff_seconds=0.01)
        result = analyzer.analyze_match("Python dev", "Backend Intern")

    assert result["success"] is True
    assert result["analysis"]["match_score"] == 82
    assert calls == [
        "gemini-flash-lite-latest",
        "gemini-flash-lite-latest",
        "gemini-3.1-flash-lite",
    ]
