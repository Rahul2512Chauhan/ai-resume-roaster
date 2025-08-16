# app.py (Final Version: Roast + Enhance + Diff + LinkedIn + Download + Session State)
import os
import re
from typing import Any, Dict
import io
import difflib
from io import BytesIO
import streamlit as st
from dotenv import load_dotenv
from docx import Document
from fpdf import FPDF

# Local utils
from utils import parser, llm_roaster
from groq import Groq

# Load environment variables
load_dotenv()
print("DEBUG: GROQ_API_KEY =", os.getenv("GROQ_API_KEY"))

# Streamlit setup
st.set_page_config(page_title="AI Resume Roaster", page_icon="🔥", layout="wide")
st.title("🔥 AI Resume Roaster & Enhancer")

# Regexes for contact extraction
EMAIL_RE = re.compile(r"[\w\.-]+@[\w\.-]+\.\w+", flags=re.I)
URL_RE = re.compile(r"(https?://\S+|www\.\S+)", flags=re.I)
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?(?:\d[\d\-\s\(\)]{6,}\d)")

# Section display order
DISPLAY_ORDER = [
    "contact","summary","projects","experience","education","skills",
    "achievements","publications","positions","interests","others","general",
]

# --- Helper functions ---
def ensure_sections(obj: Any) -> Dict[str, str]:
    if isinstance(obj, dict):
        return {str(k).lower(): (v or "").strip() for k, v in obj.items()}
    if isinstance(obj, str):
        split_fn = getattr(parser, "split_sections", None)
        if callable(split_fn):
            try:
                sections = split_fn(obj)
                if isinstance(sections, dict):
                    return {str(k).lower(): (v or "").strip() for k, v in sections.items()}
            except Exception:
                pass
        return {"general": obj.strip()}
    return {"general": ""}

def extract_contact_from_sections(sections: Dict[str, str]) -> Dict[str, Any]:
    all_text = "\n".join(v for v in sections.values() if isinstance(v, str) and v.strip())
    emails = list(dict.fromkeys(EMAIL_RE.findall(all_text)))
    raw_urls = list(dict.fromkeys(URL_RE.findall(all_text)))
    phones = list(dict.fromkeys(PHONE_RE.findall(all_text)))

    def clean_url(u: str) -> str:
        return u.rstrip(").,;")

    urls = [clean_url(u) for u in raw_urls]
    github = [u for u in urls if "github.com" in u.lower()]
    linkedin = [u for u in urls if "linkedin.com" in u.lower() or "linkedin" in u.lower()]

    # Guess name
    name_guess = ""
    candidate_lines = []
    contact_block = sections.get("contact", "").strip()
    if contact_block:
        candidate_lines = [ln.strip() for ln in contact_block.splitlines() if ln.strip()]
    else:
        for s in ("summary", "projects", "experience", "education", "general"):
            block = sections.get(s, "")
            if block:
                candidate_lines = [ln.strip() for ln in block.splitlines()[:6] if ln.strip()]
            if candidate_lines:
                break
    for ln in candidate_lines:
        if EMAIL_RE.search(ln) or PHONE_RE.search(ln) or URL_RE.search(ln):
            continue
        if len(ln.split()) <= 6 and re.fullmatch(r"[A-Za-z\-\.' ]+", ln):
            name_guess = ln
            break

    return {"name": name_guess, "emails": emails, "phones": phones, "urls": urls, "github": github, "linkedin": linkedin}

# --- LinkedIn headline ---
LINKEDIN_PROMPT = """
You are an AI career coach. 
Based on this resume, suggest a concise and catchy LinkedIn headline:
{resume_text}
"""

def linkedin_headline(resume_text: str) -> str:
    client = Groq(api_key=os.environ["GROQ_API_KEY"])
    response = client.chat.completions.create(
        model=os.environ.get("GROQ_MODEL", "llama-3.1-8b-instant"),
        messages=[{"role": "user", "content": LINKEDIN_PROMPT.format(resume_text=resume_text)}]
    )
    return response.choices[0].message.content or "N/A"

# --- File upload ---
uploaded_file = st.file_uploader("Upload your resume (PDF or DOCX)", type=["pdf", "docx"])

if uploaded_file:
    # Parse resume
    try:
        parsed = parser.parse_resume(uploaded_file)
    except Exception as e:
        st.error(f"Failed to parse resume: {e}")
        st.code("pip install PyPDF2 python-docx", language="bash")
        parsed = None

    sections: Dict[str, str] = ensure_sections(parsed)
    for key in DISPLAY_ORDER:
        sections.setdefault(key, "")

    full_text = "\n".join(v for v in sections.values() if v)
    contact = extract_contact_from_sections(sections)

    # Initialize session_state for enhanced_text
    if "enhanced_text" not in st.session_state:
        st.session_state.enhanced_text = ""

    # --- Roast ---
    with st.expander("🔥 Roast of your Resume", expanded=True):
        try:
            roast_text = llm_roaster.roast_resume(full_text)
            st.write(roast_text)
        except Exception as e:
            st.error(f"Failed to roast resume: {e}")

    # --- Enhance Resume ---
    if st.button("✨ Enhance Resume"):
        try:
            st.session_state.enhanced_text = llm_roaster.enhance_resume(full_text)
            st.success("Resume enhanced!")
        except Exception as e:
            st.session_state.enhanced_text = f"❌ Enhancement failed: {e}"
            st.error(st.session_state.enhanced_text)

    # --- Comparison, diff, LinkedIn headline ---
    if st.session_state.enhanced_text:
        enhanced_text = st.session_state.enhanced_text
        st.subheader("📝 Comparison: Original vs Enhanced")
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Original Resume**")
            st.text_area("Original", full_text, height=600)
        with col2:
            st.markdown("**Enhanced Resume**")
            st.text_area("Enhanced", enhanced_text, height=600)

        # Detailed diff
        diff = difflib.unified_diff(
            full_text.splitlines(),
            enhanced_text.splitlines(),
            lineterm=""
        )
        diff_text = "\n".join(diff)
        with st.expander("Show detailed diff"):
            st.text(diff_text)

        # LinkedIn headline
        try:
            headline = linkedin_headline(enhanced_text)
            st.subheader("🔗 Suggested LinkedIn Headline")
            st.text_area("LinkedIn Headline", headline, height=200)
        except Exception as e:
            st.error(f"Failed to generate LinkedIn headline: {e}")

        # --- Download buttons ---
        def download_docx(text: str) -> bytes:
            doc = Document()
            for line in text.splitlines():
                doc.add_paragraph(line)
            f = io.BytesIO()
            doc.save(f)
            f.seek(0)
            return f.read()

        def download_pdf(text: str) -> BytesIO:
            safe_text = (
                text.replace("–", "-")
                    .replace("—", "-")
                    .replace("•", "*")
                    .replace("…", "...")
            )

            pdf = FPDF()
            pdf.add_page()
            pdf.set_auto_page_break(auto=True, margin=15)
            pdf.set_font("Arial", size=12)

            for line in safe_text.splitlines():
                pdf.multi_cell(0, 8, line)
        
            pdf_bytes = pdf.output(dest="S")

            if isinstance(pdf_bytes , str):
                pdf_bytes = pdf_bytes.encode("latin-1")
            return BytesIO(pdf_bytes)

        col_dl1, col_dl2 = st.columns(2)
        with col_dl1:
            st.download_button("📄 Download DOCX", download_docx(enhanced_text), "Enhanced_Resume.docx")
        with col_dl2:
            st.download_button("📄 Download PDF", download_pdf(enhanced_text), "Enhanced_Resume.pdf")

    # --- Contact & Extracted Text ---
    left_col, right_col = st.columns([1,3])
    with left_col:
        st.subheader("📇 Contact (auto-extracted)")
        st.write(f"**👤 Name:** {contact.get('name') or '(not found)'}")
        st.write("**✉️ Emails:**", contact.get("emails") or "(none found)")
        st.write("**📞 Phones:**", contact.get("phones") or "(none found)")
        if contact.get("linkedin"):
            st.write("**🔗 LinkedIn:**", "\n".join(contact["linkedin"]))
        if contact.get("github"):
            st.write("**💻 GitHub:**", "\n".join(contact["github"]))
        if contact.get("urls"):
            st.write("**🌍 Other URLs:**", "\n".join([u for u in contact["urls"] if u not in contact["github"]+contact["linkedin"]]))

    with right_col:
        st.subheader("📄 Extracted Text (preview)")
        with st.expander("Show concatenated extracted text"):
            concat_text = "\n".join(f"== {k.upper()} ==\n{v}\n" for k,v in sections.items())
            st.text(concat_text)

    # --- Resume Scorecard ---
    try:
        normalized: Dict[str,str] = {k.lower(): (v or "") for k,v in sections.items()}
        raw_result = llm_roaster.evaluate(normalized)
        scores = raw_result.get("scores", {})
        st.subheader("📊 Resume Scorecard")
        c1,c2,c3,c4,c5 = st.columns(5)
        c1.metric("Structure", f"{scores.get('structure','N/A')}/10")
        c2.metric("Content", f"{scores.get('content_quality','N/A')}/10")
        c3.metric("ATS Friendliness", f"{scores.get('ats_friendliness','N/A')}/10")
        c4.metric("Skills Depth", f"{scores.get('skills_depth','N/A')}/10")
        c5.metric("Achievements", f"{scores.get('achievements','N/A')}/10")
        st.markdown(f"## ⭐ Overall score: **{scores.get('overall','N/A')}/10**")
        st.subheader("✅ Strengths")
        for s in raw_result.get("strengths", []): st.write(f"- {s}")
        st.subheader("❌ Weaknesses")
        for w in raw_result.get("weaknesses", []): st.write(f"- {w}")
        st.subheader("💡 Suggestions")
        for su in raw_result.get("suggestions", []): st.write(f"- {su}")
        red_flags = raw_result.get("red_flags", [])
        if red_flags:
            st.subheader("⚠️ Red Flags")
            for rf in red_flags: st.write(f"- {rf}")
    except Exception as e:
        st.error(f"Error running resume evaluation: {e}")

    # --- Parsed Sections ---
    st.subheader("🗂 Parsed Sections (canonical)")
    for key in DISPLAY_ORDER:
        content = sections.get(key,"")
        st.markdown(f"### ✨ {key.title()}")
        if content.strip():
            st.text(content)
        else:
            st.info("(empty)")
else:
    st.info("Upload a resume (PDF/DOCX) to parse, roast, and enhance.")
