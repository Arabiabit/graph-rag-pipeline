import os
from typing import List
from PIL import Image
import pytesseract
from markdown import markdown
import pdfplumber

from .config import settings


def extract_text_from_pdf(path: str) -> str:
    text_pages = []
    with pdfplumber.open(path) as pdf:
        for p in pdf.pages:
            t = p.extract_text()
            if t:
                text_pages.append(t)
    return "\n".join(text_pages)


def extract_text_from_md(path: str) -> str:
    with open(path, 'r', encoding='utf-8') as f:
        md = f.read()
    # convert to plain-ish text (simple)
    return markdown(md)


def extract_text_from_image(path: str) -> str:
    img = Image.open(path)
    return pytesseract.image_to_string(img, lang=settings.ocr_lang)


def chunk_text(text: str, size: int = None) -> List[str]:
    size = size or settings.chunk_size
    chunks = [text[i:i+size] for i in range(0, len(text), size)]
    return chunks
