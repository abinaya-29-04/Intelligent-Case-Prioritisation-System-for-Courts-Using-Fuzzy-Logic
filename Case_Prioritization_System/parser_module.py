import re
import os
from typing import Tuple, Dict

try:
    from docx import Document
except Exception:
    Document = None

try:
    import PyPDF2
except Exception:
    PyPDF2 = None


def _read_txt(path: str) -> str:
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        return f.read()


def _read_docx(path: str) -> str:
    if Document is None:
        raise RuntimeError('python-docx not installed')
    doc = Document(path)
    return '\n'.join(p.text for p in doc.paragraphs)


def _read_pdf(path: str) -> str:
    if PyPDF2 is None:
        raise RuntimeError('PyPDF2 not installed')
    try:
        reader = PyPDF2.PdfReader(path)
        texts = []
        for p in reader.pages:
            try:
                texts.append(p.extract_text() or '')
            except Exception:
                texts.append('')
        return '\n'.join(texts)
    except Exception:
        # fallback: try reading as text
        return _read_txt(path)


def parse_case_file(path: str) -> Tuple[str, Dict[str, float]]:
    """Return the raw text and a features dict extracted heuristically from the case text.

    Features returned (values normalized to sensible ranges):
      - severity: 0..10
      - age: 0..100 (if not found, 40)
      - public_importance: 0..10
      - adjournments: 0..10 (count)
      - sensitivity: 0..10
    """
    text = ''
    ext = os.path.splitext(path)[1].lower()
    if ext == '.txt':
        text = _read_txt(path)
    elif ext in ('.docx',):
        text = _read_docx(path)
    elif ext == '.pdf':
        text = _read_pdf(path)
    else:
        # fallback - try reading as text
        try:
            text = _read_txt(path)
        except Exception:
            text = ''

    low = text.lower()

    # Severity heuristics
    severity = 0.0
    if re.search(r'\b(murder|homicide|murderous|terror|terrorism|kidnap|kidnapping)\b', low):
        severity = 9.0
    elif re.search(r'\b(rape|assault|serious assault|grievous hurt)\b', low):
        severity = 8.0
    elif re.search(r'\b(fraud|corruption|bribery|embezzle)\b', low):
        severity = 7.0
    elif re.search(r'\b(theft|robbery|burglary)\b', low):
        severity = 6.0
    elif re.search(r'\b(dispute|disagreement|land|property|contract)\b', low):
        severity = 5.0
    else:
        # presence of words like 'severe', 'critical'
        if 'severe' in low or 'critical' in low or 'urgent' in low:
            severity = 7.0
        elif 'minor' in low:
            severity = 2.0
        else:
            severity = 4.0

    # Age heuristics: look for ages like 'age 45' or 'aged 45' or '45-year'
    age = 40
    m = re.search(r'\b(age(?:d)?\s*(?:of)?\s*(\d{1,3}))\b', low)
    if m:
        try:
            age = int(m.group(2))
        except Exception:
            age = 40
    else:
        m2 = re.search(r'(\d{1,3})[- ]?year', low)
        if m2:
            try:
                age = int(m2.group(1))
            except Exception:
                age = 40

    if age < 0 or age > 120:
        age = 40

    # Public importance heuristics
    pub = 0.0
    if re.search(r'\b(public interest|media|national|important|high profile|public attention)\b', low):
        pub = 9.0
    elif re.search(r'\b(local|community|private)\b', low):
        pub = 4.0
    else:
        pub = 3.0

    # Adjournments: look for numbers followed by adjourn
    adj = 0
    m = re.findall(r'(adjourned|adjournment|adjournments).*?(\d+)', low)
    if m:
        # take first captured number
        try:
            adj = int(m[0][1])
        except Exception:
            adj = 0
    else:
        # phrases like 'adjourned several times'
        if 'adjourned several' in low or 'adjourned many' in low or 'adjourned multiple' in low:
            adj = 3

    adj = max(0, min(adj, 10))

    # Sensitivity heuristics: sex crimes, children, national security, political
    sens = 0.0
    if re.search(r'\b(child|minor|sexual|rape|sex crime|national security|classified|state secret|politic)\b', low):
        sens = 9.0
    elif re.search(r'\b(confidential|private|sensitive)\b', low):
        sens = 7.0
    else:
        sens = 3.0

    features = {
        'severity': float(severity),
        'age': float(age),
        'public_importance': float(pub),
        'adjournments': float(adj),
        'sensitivity': float(sens),
    }

    return text, features
