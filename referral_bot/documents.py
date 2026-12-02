"""Bounded local document decoding. No network or external document links."""
import hashlib
import io
import json
import os
import shutil
import zipfile
from pathlib import Path
from threading import Lock
from .models import Document, Page

MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 50
PDF_LOCK = Lock()


def virtual_pages(text):
    """Bound virtual pages without severing words, doses or short paragraphs."""
    import re
    page=''
    for paragraph in re.split(r'(?<=\n)(?=\r?\n)',text):
        atoms=[paragraph] if len(paragraph)<=6000 else paragraph.splitlines(keepends=True)
        for atom in atoms:
            if len(atom)>6000:
                raise ValueError('Text line exceeds 6000 characters. Supply shorter paragraphs; no text was silently split.')
            if page and len(page)+len(atom)>6000:
                yield page
                page=''
            page+=atom
    if page:yield page

# Images covering less than this share of a typed page are a logo, stamp or signature, not a scan.
SMALL_IMAGE_SHARE = 0.15


def image_share(pdf_page):
    """Share of the page area covered by embedded images; 1.0 whenever it cannot be measured."""
    try:
        import pypdfium2.raw as raw
        width, height = pdf_page.get_size()
        area = 0.0
        for item in pdf_page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE]):
            left, bottom, right, top = item.get_bounds()
            area += max(0.0, min(right, width) - max(left, 0.0)) * max(0.0, min(top, height) - max(bottom, 0.0))
        return min(1.0, area / (width * height))
    except Exception:
        return 1.0


def tesseract_path():
    choices = [os.environ.get('TESSERACT_CMD'),
               str(Path(__file__).resolve().parents[1] / 'vendor/tesseract/tesseract.exe'), shutil.which('tesseract'),
               r'C:\Program Files\Tesseract-OCR\tesseract.exe']
    return next((p for p in choices if p and Path(p).is_file()), None)

def ocr(image):
    from .ocr import recognize
    executable=tesseract_path()
    if not executable: raise ValueError('Tesseract is missing. Install the bundled OCR resources.')
    engine=os.environ.get('REFERRAL_OCR_ENGINE', 'auto')
    if engine=='auto':
        engine='rapidocr' if (Path(__file__).resolve().parents[1]/'vendor/rapidocr/models.json').is_file() else 'tesseract'
    if engine not in ('tesseract','rapidocr'): raise ValueError('Unknown OCR engine.')
    return recognize(image,engine,executable)


def ocr_page(number, image):
    from .ocr import OCR_VERSION
    result=ocr(image)
    # Support a plain-text OCR function in document-decoder tests.
    return Page(number=number, method='ocr', ocr_version=OCR_VERSION, **result) if isinstance(result,dict) else Page(number=number,text=result,method='ocr',ocr_version=OCR_VERSION)


def read_document(filename: str, data: bytes, document_id: str, remaining=MAX_PAGES):
    doc = Document(document_id=document_id, filename=Path(filename).name,
                   sha256=hashlib.sha256(data).hexdigest())
    try:
        if not data or len(data) > MAX_BYTES:
            raise ValueError('File must be nonempty and at most 20MB.')
        if remaining < 1:
            raise ValueError('Case exceeds 50 pages. Start a separate case or reduce the packet.')
        ext = Path(filename).suffix.lower()
        if ext in ('.txt', '.json'):
            text = data.decode('utf-8-sig')
            if '\x00' in text:
                raise ValueError('Text file contains binary data.')
            if ext == '.json':
                text = json.dumps(json.loads(text), ensure_ascii=False, indent=2)
            # Virtual pages bound text processing as well as physical pages.
            for page_text in virtual_pages(text):
                doc.pages.append(Page(number=len(doc.pages)+1, text=page_text,method='text_lines_v2'))
        elif ext == '.pdf':
            if not data.startswith(b'%PDF-'):
                raise ValueError('File contents are not PDF.')
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise ValueError('Encrypted PDF: supply an unlocked copy.')
            if len(reader.pages) > remaining:
                raise ValueError('Case exceeds 50 pages.')
            rendered = None
            try:
                for i, page in enumerate(reader.pages):
                    text = page.extract_text() or ''
                    scanned = bool(page.images)
                    if len(''.join(text.split())) < 40 or scanned:
                        import pypdfium2 as pdfium
                        with PDF_LOCK:
                            if rendered is None:
                                rendered = pdfium.PdfDocument(data)
                            p = rendered[i]
                            try:
                                # A typed page with only a logo keeps its exact text: OCR would be slower,
                                # less accurate, and would hold back the patient's identity for checking.
                                # An undecodable text layer (replacement characters) is not exact text.
                                if (scanned and len(''.join(text.split())) >= 40 and text.count('�') < len(text) * .02
                                        and image_share(p) < SMALL_IMAGE_SHARE):
                                    doc.pages.append(Page(number=i+1, text=text, method='pdf_text'))
                                    continue
                                width, height = p.get_size()
                                if width * height * 9 > 40_000_000:
                                    raise ValueError('PDF page too large to render safely.')
                                scale=min(300/72,(40_000_000/(width*height))**.5)
                                bitmap = p.render(scale=scale)
                                try:
                                    image = bitmap.to_pil().copy()
                                finally:
                                    bitmap.close()
                            finally:
                                p.close()
                        # OCR owns its pixels; it need not block other PDF rendering.
                        with image:
                            decoded = ocr_page(i+1, image)
                        if text.strip() and scanned:
                            decoded.warnings.append('Mixed text/image page: verify coverage against the original.')
                        doc.pages.append(decoded)
                    else:
                        doc.pages.append(Page(number=i+1, text=text, method='pdf_text'))
            finally:
                if rendered is not None:
                    with PDF_LOCK:
                        rendered.close()
        elif ext in ('.png', '.jpg', '.jpeg', '.tif', '.tiff'):
            from PIL import Image
            expected = {'.png': 'PNG', '.jpg': 'JPEG', '.jpeg': 'JPEG', '.tif': 'TIFF', '.tiff': 'TIFF'}
            with Image.open(io.BytesIO(data)) as im:
                if im.format != expected[ext]:
                    raise ValueError('Image contents do not match its extension.')
                if getattr(im, 'n_frames', 1) > remaining:
                    raise ValueError('Case exceeds 50 pages.')
                for i in range(getattr(im, 'n_frames', 1)):
                    im.seek(i)
                    doc.pages.append(ocr_page(i+1, im.copy()))
        elif ext == '.docx':
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if 'word/document.xml' not in z.namelist():
                    raise ValueError('Not a Word document.')
                if sum(x.file_size for x in z.infolist()) > 50 * 1024 * 1024:
                    raise ValueError('Expanded Word file is too large.')
                if any(n.startswith('word/media/') for n in z.namelist()):
                    raise ValueError('Word file includes images. Export to PDF so all content can be reviewed.')
            from docx import Document as WordDocument
            from docx.table import Table
            from docx.text.paragraph import Paragraph
            word = WordDocument(io.BytesIO(data))
            lines = []
            for block in word.iter_inner_content():
                if isinstance(block, Paragraph):
                    lines.append(block.text)
                elif isinstance(block, Table):
                    lines.extend(' | '.join(c.text for c in row.cells) for row in block.rows)
            for section in word.sections:
                lines.extend(p.text for p in section.header.paragraphs)
                lines.extend(p.text for p in section.footer.paragraphs)
            text = '\n'.join(lines)
            for page_text in virtual_pages(text):
                doc.pages.append(Page(number=len(doc.pages)+1, text=page_text, method='docx_lines_v2'))
        else:
            raise ValueError('Unsupported format. Use TXT, JSON, PDF, PNG, JPG, TIFF, or DOCX.')
        if len(doc.pages) > remaining:
            doc.pages = []
            raise ValueError('Case exceeds 50 pages.')
        if not any(p.text.strip() for p in doc.pages):
            raise ValueError('Document contains no readable text.')
    except Exception as exc:
        doc.status = 'error'
        doc.error = str(exc)
    return doc
