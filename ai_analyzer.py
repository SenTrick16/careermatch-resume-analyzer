<<<<<<< HEAD
import json
import os
import re
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

DEFAULT_MODEL_CANDIDATES = [
    "gemini-flash-lite-latest",
    "gemini-3.1-flash-lite",
    "gemini-flash-latest",
]

REQUIRED_FIELDS = (
    "match_score",
    "score_explanation",
    "key_strengths",
    "key_gaps",
    "missing_keywords",
    "improvement_suggestions",
)


class ResumeAnalyzer:
    """Evaluates resume-to-job-description match using the Google GenAI SDK."""

    def __init__(self, max_retries: int = 2, base_backoff_seconds: float = 0.5):
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key or api_key == "your_api_key_here_replace_with_yours":
            raise ValueError(
                "GEMINI_API_KEY is not configured. Create a .env file with a valid GEMINI_API_KEY."
            )

        self.max_retries = max_retries
        self.base_backoff_seconds = base_backoff_seconds
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(api_version="v1beta"),
        )
        custom_model = os.getenv("GEMINI_MODEL", "").strip()
        self.model_candidates = [custom_model] if custom_model else list(DEFAULT_MODEL_CANDIDATES)
        self.model_name = self.model_candidates[0]

    @staticmethod
    def _is_model_unavailable(exc: Exception) -> bool:
        msg = str(exc).lower()
        return "404" in msg or "not found" in msg or "no longer available" in msg

    @staticmethod
    def _is_transient_error(exc: Exception) -> bool:
        msg = str(exc).lower()
        transient_markers = (
            "429",
            "500",
            "502",
            "503",
            "504",
            "resource exhausted",
            "unavailable",
            "timeout",
            "timed out",
            "connection",
        )
        return any(marker in msg for marker in transient_markers)

    def _generate_with_retry_and_fallback(self, prompt: str) -> str:
        """Call GenAI with bounded exponential backoff on transient errors and model fallback on 404."""
        last_error: Exception | None = None

        for model_name in self.model_candidates:
            self.model_name = model_name
            for attempt in range(self.max_retries + 1):
                try:
                    response = self.client.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json"
                        ),
                    )
                    text = getattr(response, "text", None)
                    if not text or not text.strip():
                        raise ValueError("Empty response returned from Gemini API")
                    return text.strip()
                except Exception as exc:
                    last_error = exc
                    if self._is_model_unavailable(exc):
                        break
                    if self._is_transient_error(exc):
                        if attempt < self.max_retries:
                            delay = self.base_backoff_seconds * (2 ** attempt)
                            time.sleep(delay)
                            continue
                        break
                    raise

        if last_error is not None:
            raise last_error
        raise RuntimeError("No Gemini model candidates configured")

    @staticmethod
    def _extract_json(response_text: str) -> dict:
        """Strip optional markdown fences and parse the JSON payload."""
        cleaned = response_text.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        elif cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()

        if not cleaned.startswith("{"):
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                cleaned = match.group(0)

        return json.loads(cleaned)

    @staticmethod
    def _normalize_score(raw_score) -> int:
        if isinstance(raw_score, bool):
            raise ValueError("Invalid match_score type")
        if isinstance(raw_score, str):
            score_match = re.search(r"-?\d+(?:\.\d+)?", raw_score)
            if not score_match:
                raise ValueError("Invalid match_score value from AI response")
            numeric_score = float(score_match.group(0))
        else:
            numeric_score = float(raw_score)
        return max(0, min(100, int(round(numeric_score))))

    def analyze_match(self, resume_text: str, job_description: str) -> dict:
        """Analyze how well resume matches job description."""
=======
import google.generativeai as genai
import json
import os
from dotenv import load_dotenv

load_dotenv()

class ResumeAnalyzer:
    
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY not found in environment variables")
        
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel("gemini-2.5-flash")
    
    def analyze_match(self, resume_text, job_description):
        """Analyze how well resume matches job description"""
        
>>>>>>> b0ac677b10a67d498e2a4952613532606600aaf9
        prompt = f"""
        Compare the following resume with the job description and provide a detailed analysis.

        RESUME:
        {resume_text}

        JOB DESCRIPTION:
        {job_description}

        Return your response in VALID JSON format (no markdown, no code blocks, pure JSON):

        {{
            "match_score": <number 0-100>,
            "score_explanation": "<brief explanation of the score>",
            "key_strengths": [<list of 3-4 key strengths matching the job>],
            "key_gaps": [<list of 3-4 missing skills or experience>],
            "missing_keywords": [<list of 3-4 important keywords from job description not in resume>],
            "improvement_suggestions": [<list of 4-5 actionable suggestions to improve match>]
        }}

        Make sure all fields are present and the JSON is valid. Return ONLY the JSON, nothing else.
        """

        try:
<<<<<<< HEAD
            response_text = self._generate_with_retry_and_fallback(prompt)
            analysis = self._extract_json(response_text)

            for field in REQUIRED_FIELDS:
                if field not in analysis:
                    return {
                        "success": False,
                        "error": f"Missing required field in response: {field}",
                    }

            analysis["match_score"] = self._normalize_score(analysis["match_score"])
            analysis["score_explanation"] = str(analysis["score_explanation"])
            for list_field in (
                "key_strengths",
                "key_gaps",
                "missing_keywords",
                "improvement_suggestions",
            ):
                raw_items = analysis[list_field]
                if not isinstance(raw_items, list):
                    raw_items = [str(raw_items)]
                analysis[list_field] = [str(item) for item in raw_items if str(item).strip()]

            return {
                "success": True,
                "analysis": analysis,
            }

        except json.JSONDecodeError as e:
            return {
                "success": False,
                "error": f"Invalid JSON in API response: {str(e)}",
            }
        except ValueError as e:
            return {
                "success": False,
                "error": str(e),
=======
            response = self.model.generate_content(prompt)
            response_text = response.text.strip()
            
            # Remove markdown code blocks if present
            if response_text.startswith("```json"):
                response_text = response_text[7:]  # Remove ```json
            if response_text.startswith("```"):
                response_text = response_text[3:]  # Remove ```
            if response_text.endswith("```"):
                response_text = response_text[:-3]  # Remove ```
            
            response_text = response_text.strip()
            
            # Parse JSON response
            analysis = json.loads(response_text)
            
            # Validate required fields
            required_fields = [
                "match_score",
                "score_explanation",
                "key_strengths",
                "key_gaps",
                "missing_keywords",
                "improvement_suggestions"
            ]
            
            for field in required_fields:
                if field not in analysis:
                    return {
                        "success": False,
                        "error": f"Missing required field in response: {field}"
                    }
            
            # Ensure match_score is between 0-100
            analysis["match_score"] = max(0, min(100, int(analysis["match_score"])))
            
            return {
                "success": True,
                "analysis": analysis
            }
            
        except json.JSONDecodeError as e:
            return {
                "success": False,
                "error": f"Invalid JSON in API response: {str(e)}"
>>>>>>> b0ac677b10a67d498e2a4952613532606600aaf9
            }
        except Exception as e:
            return {
                "success": False,
<<<<<<< HEAD
                "error": f"Error analyzing resume: {str(e)}",
            }
=======
                "error": f"Error analyzing resume: {str(e)}"
            }
>>>>>>> b0ac677b10a67d498e2a4952613532606600aaf9
