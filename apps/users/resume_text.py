import io
from pathlib import Path


def _decode_text(data: bytes) -> str:
    for encoding in ('utf-8', 'utf-16', 'cp1252', 'latin-1'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode('utf-8', errors='ignore')


def _extract_pdf_text(data: bytes) -> str:
    chunks = []

    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                chunks.append(page.extract_text() or '')
    except Exception:
        chunks = []

    text = '\n'.join(chunk for chunk in chunks if chunk.strip())
    if text.strip():
        return text

    try:
        from PyPDF2 import PdfReader

        reader = PdfReader(io.BytesIO(data))
        chunks = [(page.extract_text() or '') for page in reader.pages]
    except Exception:
        chunks = []

    return '\n'.join(chunk for chunk in chunks if chunk.strip())


def _extract_docx_text(data: bytes) -> str:
    try:
        import docx

        document = docx.Document(io.BytesIO(data))
    except Exception:
        return ''

    lines = [para.text.strip() for para in document.paragraphs if para.text and para.text.strip()]
    return '\n'.join(lines)


def extract_resume_text_from_bytes(data: bytes, filename: str = '') -> str:
    if not data:
        return ''

    ext = Path(filename or '').suffix.lower()
    text = ''

    if ext == '.pdf':
        text = _extract_pdf_text(data)
    elif ext == '.docx':
        text = _extract_docx_text(data)
    elif ext in {'.txt', '.md', '.csv', '.json'}:
        text = _decode_text(data)

    if not text.strip():
        text = _extract_pdf_text(data)
    if not text.strip():
        text = _extract_docx_text(data)
    if not text.strip():
        text = _decode_text(data)

    return (text or '').strip()


def extract_resume_text_from_uploaded(uploaded_file) -> str:
    if not uploaded_file:
        return ''

    start = uploaded_file.tell() if hasattr(uploaded_file, 'tell') else None
    data = uploaded_file.read()
    if start is not None:
        uploaded_file.seek(start)

    return extract_resume_text_from_bytes(data, getattr(uploaded_file, 'name', ''))


def extract_resume_text_from_path(path: str) -> str:
    if not path:
        return ''

    file_path = Path(path)
    if not file_path.exists() or not file_path.is_file():
        return ''

    data = file_path.read_bytes()
    return extract_resume_text_from_bytes(data, file_path.name)
