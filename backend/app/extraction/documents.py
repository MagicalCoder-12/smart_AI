"""Document loading: PDF text + rendered pages, images, optional Tesseract OCR, source highlights."""
from __future__ import annotations

import shutil
from io import BytesIO
from pathlib import Path
from typing import Any

import pymupdf as fitz  # PyMuPDF (modern import name)
from PIL import Image, ImageOps

from .. import config

TESSERACT_CANDIDATES = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    r"C:\Users\ajith\AppData\Local\Programs\Tesseract-OCR\tesseract.exe",
)


def find_tesseract() -> str | None:
    """Locate the Tesseract binary without requiring it to be on PATH."""
    if config.TESSERACT_CMD:
        candidate = Path(config.TESSERACT_CMD)
        if candidate.exists():
            return str(candidate)
    on_path = shutil.which("tesseract")
    if on_path:
        return on_path
    for candidate in TESSERACT_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    return None


def ocr_available() -> bool:
    return find_tesseract() is not None


def _ocr(image: Image.Image) -> str:
    """Return OCR text, or '' when Tesseract is unavailable or fails."""
    binary = find_tesseract()
    if not binary:
        return ""
    try:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = binary
        return pytesseract.image_to_string(image, config=f"--psm {config.TESSERACT_PSM}") or ""
    except Exception:
        return ""


def _pixmap_image(page: fitz.Page) -> Image.Image:
    pix = page.get_pixmap(matrix=fitz.Matrix(1.6, 1.6), alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


class LoadedDocument:
    def __init__(self, pages: list[dict[str, Any]], doc: fitz.Document | None):
        self.pages = pages
        self._doc = doc

    @property
    def text(self) -> str:
        return "\n".join(page["text"] for page in self.pages)

    @property
    def ocr_used(self) -> bool:
        return any(page.get("ocr_used") for page in self.pages)

    def render_page(self, number: int) -> bytes | None:
        for page in self.pages:
            if page["number"] == number:
                return page["render"]
        return None

    def highlights(self, fields: dict[str, Any]) -> list[dict[str, Any]]:
        if self._doc is None:
            return []  # images have no searchable text layer
        queries: list[tuple[str, str]] = []
        for name, field in fields.items():
            if name == "line_items":
                continue
            if not isinstance(field, dict):
                continue
            query = str(field.get("evidence") or field.get("value") or "").strip()
            if query:
                queries.append((name, query[:90]))
        for index, item in enumerate(fields.get("line_items") or []):
            if not isinstance(item, dict):
                continue
            query = str(item.get("description") or "").strip()
            if query:
                queries.append((f"line_items[{index}].description", query[:90]))

        out: list[dict[str, Any]] = []
        for page_index, page in enumerate(self._doc):
            width, height = page.rect.width, page.rect.height
            if not width or not height:
                continue
            for name, query in queries:
                try:
                    rects = page.search_for(query)
                except Exception:
                    rects = []
                for rect in rects[:2]:
                    out.append(
                        {
                            "field": name,
                            "page": page_index + 1,
                            "x0": round(rect.x0 / width, 5),
                            "y0": round(rect.y0 / height, 5),
                            "x1": round(rect.x1 / width, 5),
                            "y1": round(rect.y1 / height, 5),
                        }
                    )
        return out


def load_document(path: str | Path) -> LoadedDocument:
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        doc = fitz.open(path)
        pages: list[dict[str, Any]] = []
        for index, page in enumerate(doc):
            text = page.get_text("text") or ""
            if len(text.strip()) < 20:
                text = _ocr(_pixmap_image(page))
            pix = page.get_pixmap(matrix=fitz.Matrix(1.6, 1.6), alpha=False)
            pages.append(
                {
                    "number": index + 1,
                    "text": text,
                    "render": pix.tobytes("png"),
                    "ocr_used": len((page.get_text("text") or "").strip()) < 20 and bool(text.strip()),
                }
            )
        return LoadedDocument(pages, doc)

    image = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    text = _ocr(image)
    return LoadedDocument(
        [
            {
                "number": 1,
                "text": text,
                "render": buffer.getvalue(),
                "ocr_used": bool(text.strip()),
            }
        ],
        None,
    )


def refresh_highlights(path: str | Path, fields: dict[str, Any]) -> list[dict[str, Any]]:
    """Recompute highlight boxes after a clerk edits fields."""
    try:
        return load_document(path).highlights(fields)
    except Exception:
        return []
