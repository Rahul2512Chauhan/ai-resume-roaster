from typing import List, Optional, Dict
import re
import PyPDF2
import docx


def parse_pdf(file) -> str:
    """Extract text from a PDF file."""
    pdf_reader = PyPDF2.PdfReader(file)
    text: List[str] = []
    for page in pdf_reader.pages:
        page_text = page.extract_text()
        if page_text:
            text.append(page_text)
    return "\n".join(text)


def parse_docx(file) -> str:
    """Extract text from a DOCX file."""
    doc = docx.Document(file)
    text: List[str] = []
    for para in doc.paragraphs:
        if para.text.strip():
            text.append(para.text.strip())
    return "\n".join(text)


def clean_text(text: str) -> str:
    """Basic cleaning: remove weird spaces, multiple newlines, etc."""
    text = text.replace("\xa0", " ")  # non-breaking spaces
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)


def extract_contact_info(text: str) -> Dict[str, str]:
    """Extract name, email, phone, and links from resume text."""
    lines = text.splitlines()
    name = ""
    # First non-empty line as name candidate
    for ln in lines:
        if ln.strip() and not re.search(r"(resume|curriculum|vitae)", ln, re.I):
            name = ln.strip()
            break

    email = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    phone = re.findall(r"\+?\d[\d\s\-]{8,}\d", text)
    links = re.findall(r"(https?://[^\s]+)", text)

    return {
        "name": name,
        "email": email[0] if email else "",
        "phone": phone[0] if phone else "",
        "links": ", ".join(links) if links else ""
    }


def split_sections(text: str) -> Dict[str, str]:
    """
    Split resume text into structured sections using common headings
    and heuristics for achievements/contact.
    """
    sections = {
        "projects": [],
        "experience": [],
        "education": [],
        "skills": [],
        "achievements": [],
        "publications": [],
        "positions": [],
        "interests": [],
        "contact": [],
        "others": []
    }

    patterns = {
        "projects": r"(projects?|academic\s*projects?)",
        "experience": r"(experience|internship|work\s*history)",
        "education": r"(education|academic\s*background)",
        "skills": r"(skills?|technical\s*skills?)",
        "achievements": r"(achievements?|awards?)",
        "publications": r"(publications?|papers?)",
        "positions": r"(positions?|extra\s*curriculars?|responsibility)",
        "interests": r"(interests?|area\s*of\s*interest)",
        "contact": r"(contact|details|information)"
    }

    lines = text.split("\n")
    current_section = "others"

    for line in lines:
        lline = line.lower().strip()
        matched = False
        for section, pattern in patterns.items():
            if re.search(pattern, lline, re.IGNORECASE):
                current_section = section
                matched = True
                break

        if not matched:
            # Heuristic: classify "orphan" lines into better sections
            if re.search(r"(award|secured|won|organized|achiev|led)", lline):
                sections["achievements"].append(line)
            elif re.search(r"(president|secretary|member|coordinator|nss|fest|club)", lline):
                sections["positions"].append(line)
            else:
                sections[current_section].append(line)

    # Join back
    return {sec: "\n".join(content).strip() for sec, content in sections.items() if content}


def parse_resume(file) -> Dict[str, str]:
    """Parse uploaded resume file into structured dict of sections + contact."""
    filename = file.name.lower()
    raw_text: Optional[str] = None

    if filename.endswith(".pdf"):
        raw_text = parse_pdf(file)
    elif filename.endswith(".docx"):
        raw_text = parse_docx(file)
    else:
        raise ValueError("Unsupported file format")

    cleaned = clean_text(raw_text or "")
    sections = split_sections(cleaned)

    # Always attach contact info
    contact_info = extract_contact_info(cleaned)
    sections["contact"] = "\n".join(
        [f"{k.title()}: {v}" for k, v in contact_info.items() if v]
    )

    return sections
