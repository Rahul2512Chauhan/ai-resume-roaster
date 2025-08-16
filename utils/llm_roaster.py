# utils/llm_roaster.py
import os
import json
import re
from typing import Dict, Any, Optional
from dotenv import load_dotenv
from groq import Groq
from utils.prompts import ROAST_PROMPT ,ENHANCE_PROMPT

# Load env
load_dotenv(override=True)

MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")


def _ensure_api_key():
    if not GROQ_API_KEY:
        raise EnvironmentError(
            "🚨 Missing GROQ_API_KEY. Add it to your .env file or export it in your shell."
        )


def _shorten(text: str, max_chars: int = 3000) -> str:
    if not text:
        return ""
    text = text.strip()
    if len(text) <= max_chars:
        return text
    head = text[: max_chars // 2]
    tail = text[-(max_chars // 2):]
    return head + "\n\n...[truncated]...\n\n" + tail


def _compose_prompt(sections: Dict[str, str]) -> str:
    parts = [
        "You are an expert resume reviewer and career coach. "
        "Given the resume sections below, produce a JSON object with these keys:\n\n"
        "scores: {structure, content_quality, ats_friendliness, skills_depth, achievements, overall} "
        "(each 0–10),\n"
        "strengths: [short strings],\n"
        "weaknesses: [short strings],\n"
        "suggestions: [actionable short strings],\n"
        "red_flags: [short strings].\n\n"
        "Return ONLY valid JSON — no explanations."
    ]

    for key, value in sections.items():
        v_short = _shorten(value or "", 3000)
        parts.append(f"### {key.upper()} ###\n{v_short}\n")

    return "\n".join(parts)


def _extract_json_from_text(text: str) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        pass

    match = re.search(r"(\{.*\})", text, re.DOTALL)
    if match:
        candidate = match.group(1)
        try:
            return json.loads(candidate)
        except Exception:
            cand2 = candidate.replace("\n", " ").replace("'", '"')
            cand2 = re.sub(r",\s*([}\]])", r"\1", cand2)
            try:
                return json.loads(cand2)
            except Exception:
                return None
    return None


# 🔥 Roast function
def roast_resume(resume_text: str) -> str:
    _ensure_api_key()
    client = Groq(api_key=GROQ_API_KEY)

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "You are ResumeRoastGPT — savage but helpful."},
                {"role": "user", "content": ROAST_PROMPT.format(resume_text=_shorten(resume_text))}
            ],
            temperature=0.8,
            max_tokens=600,
        )
        content = response.choices[0].message.content
        return content if content is not None else ""
    except Exception as e:
        raise RuntimeError(f"Groq API error during roast: {e}")


# 📝 ATS/structured evaluation
def evaluate(sections: Dict[str, str]) -> Dict[str, Any]:
    _ensure_api_key()
    client = Groq(api_key=GROQ_API_KEY)
    prompt = _compose_prompt(sections)

    try:
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "You are a precise JSON-output resume reviewer."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.0,
            max_tokens=1200,
        )
    except Exception as e:
        raise RuntimeError(f"Groq API error: {e}")

    # ✅ Fix: correct Groq SDK response structure
    try:
        content_text = resp.choices[0].message.content
    except Exception:
        raise RuntimeError(f"Unexpected Groq response format: {resp}")

    if not content_text:
        raise RuntimeError("Model returned empty response.")

    parsed = _extract_json_from_text(content_text)
    if parsed is None:
        raise RuntimeError(f"Model did not return JSON. Snippet:\n{content_text[:500]}")

    # Normalize scores
    expected = ["structure", "content_quality", "ats_friendliness", "skills_depth", "achievements", "overall"]
    normalized_scores = {}
    for k in expected:
        val = parsed.get("scores", {}).get(k)
        try:
            normalized_scores[k] = round(float(val), 1)
        except Exception:
            m = re.search(r"(\d+(\.\d+)?)", str(val or ""))
            normalized_scores[k] = float(m.group(1)) if m else 0.0

    def _norm_list(x):
        if isinstance(x, str):
            return [s.strip() for s in re.split(r"[\n,]+", x) if s.strip()]
        if isinstance(x, list):
            return [str(i).strip() for i in x if str(i).strip()]
        return []

    return {
        "scores": normalized_scores,
        "strengths": _norm_list(parsed.get("strengths")),
        "weaknesses": _norm_list(parsed.get("weaknesses")),
        "suggestions": _norm_list(parsed.get("suggestions")),
        "red_flags": _norm_list(parsed.get("red_flags")),
    }


# utils/llm_roaster.py
def enhance_resume(resume_text: str) -> str:
    from groq import Groq
    client = Groq(api_key=os.environ["GROQ_API_KEY"])
    response = client.chat.completions.create(
        model=os.environ.get("GROQ_MODEL", "llama-3.1-8b-instant"),
        messages=[
            {"role": "system", "content": "You are ResumeEnhancerGPT — make resumes recruiter-friendly."},
            {"role": "user", "content": ENHANCE_PROMPT.format(resume_text=resume_text)}
        ]
    )
    return response.choices[0].message.content or "Enhancement failed."
