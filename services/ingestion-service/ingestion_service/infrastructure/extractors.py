"""Text extraction for the supported file types.

Status (verified by tests/unit/test_extractors.py):
  * PDF  — PyMuPDF text layer. Scanned PDFs need OCR (optional, off by default).
  * DOCX — python-docx paragraphs and tables, with heading tracking.
  * TXT / MD — decoded text.
  * CSV  — pandas, rows rendered as ``column: value`` records.
  * HTML — BeautifulSoup text extraction (script/style removed).

Not implemented: legacy ``.doc``, ``.xlsx``, ``.pptx``, images.
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from nexus_common.exceptions import UnsupportedMediaTypeError, ValidationError
from nexus_common.text import collapse_whitespace
from nexus_observability.logging import get_logger

logger = get_logger(__name__)

MAX_PDF_PAGES = 2000


@dataclass(frozen=True)
class ExtractedSection:
    """A contiguous block of text with its provenance."""

    text: str
    page_number: int | None = None
    section: str | None = None


@dataclass(frozen=True)
class ExtractedDocument:
    sections: list[ExtractedSection]
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return "\n\n".join(section.text for section in self.sections if section.text.strip())

    @property
    def char_count(self) -> int:
        return sum(len(section.text) for section in self.sections)


class OcrEngine(Protocol):
    """Renders text from an image."""

    name: str

    async def extract_text(self, image_png: bytes) -> str | None: ...


class NullOcrEngine:
    """OCR is unavailable: scanned pages produce no text and a warning."""

    name = "disabled"

    async def extract_text(self, image_png: bytes) -> str | None:
        return None


class TesseractOcrEngine:
    """Optional Tesseract adapter.

    Requires ``pip install pytesseract pillow`` **and** the Tesseract binary on
    PATH. Not installed by default and not enabled by default.
    """

    name = "tesseract"

    def __init__(self, language: str = "eng") -> None:
        self.language = language

    async def extract_text(self, image_png: bytes) -> str | None:
        import asyncio

        def _run() -> str | None:
            try:
                import pytesseract
                from PIL import Image
            except ImportError as exc:  # pragma: no cover - optional path
                raise ValidationError(
                    "Tesseract OCR requires pytesseract and pillow.",
                    code="ocr_unavailable",
                ) from exc
            image = Image.open(io.BytesIO(image_png))
            text = pytesseract.image_to_string(image, lang=self.language)
            return text.strip() or None

        return await asyncio.to_thread(_run)


def _clean_meta(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except (TypeError, ValueError):
            return str(value)
    if isinstance(value, str):
        text = collapse_whitespace(value)
        return text or None
    return value


def _file_metadata(**values: Any) -> dict[str, Any]:
    """Original file properties, without inventing missing values."""
    return {key: _clean_meta(value) for key, value in values.items() if _clean_meta(value)}


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "utf-16", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValidationError("The text file encoding could not be detected.")


class PdfExtractor:
    extensions = (".pdf",)

    def __init__(self, *, ocr: OcrEngine | None = None, ocr_page_limit: int = 20) -> None:
        self.ocr = ocr or NullOcrEngine()
        self.ocr_page_limit = ocr_page_limit

    async def extract(self, data: bytes, *, filename: str) -> ExtractedDocument:
        import pymupdf

        sections: list[ExtractedSection] = []
        empty_pages: list[int] = []
        ocr_pages = 0
        try:
            document = pymupdf.open(stream=data, filetype="pdf")
        except Exception as exc:  # pymupdf raises its own error types
            raise ValidationError("The PDF could not be opened.", code="pdf_unreadable") from exc

        try:
            page_count = document.page_count
            if page_count > MAX_PDF_PAGES:
                raise ValidationError(
                    f"The PDF has {page_count} pages; the limit is {MAX_PDF_PAGES}."
                )
            for index in range(page_count):
                page = document.load_page(index)
                text = (page.get_text("text") or "").strip()
                table_text = ""
                try:
                    finder = page.find_tables()
                    table_rows: list[str] = []
                    for table in getattr(finder, "tables", []):
                        for row in table.extract():
                            cells = [collapse_whitespace(str(cell or "")) for cell in row]
                            if any(cells):
                                table_rows.append(" | ".join(cells))
                    if table_rows:
                        table_text = "\n".join(table_rows)
                except Exception:
                    table_text = ""
                if not text and ocr_pages < self.ocr_page_limit:
                    rendered = await self._ocr_page(page)
                    ocr_pages += 1
                    if rendered:
                        text = rendered
                if not text and not table_text:
                    empty_pages.append(index + 1)
                    continue
                combined = text
                if table_text:
                    combined = f"{text}\n\n{table_text}".strip() if text else table_text
                sections.append(ExtractedSection(text=combined, page_number=index + 1))
            pdf_metadata = getattr(document, "metadata", None) or {}
            metadata: dict[str, Any] = {
                "page_count": page_count,
                "ocr_pages": ocr_pages,
                "ocr_engine": self.ocr.name,
                "file_metadata": _file_metadata(
                    title=pdf_metadata.get("title"),
                    author=pdf_metadata.get("author"),
                    subject=pdf_metadata.get("subject"),
                    keywords=pdf_metadata.get("keywords"),
                    created=pdf_metadata.get("creationDate"),
                    modified=pdf_metadata.get("modDate"),
                ),
                "table_count": sum(1 for section in sections if " | " in section.text),
            }
            if empty_pages:
                metadata["pages_without_text"] = empty_pages[:50]
                logger.warning(
                    "pdf pages without a text layer",
                    extra={"filename": filename, "pages": empty_pages[:20]},
                )
            return ExtractedDocument(sections=sections, metadata=metadata)
        finally:
            document.close()

    async def _ocr_page(self, page: Any) -> str | None:
        if isinstance(self.ocr, NullOcrEngine):
            return None
        pixmap = page.get_pixmap(dpi=150)
        return await self.ocr.extract_text(pixmap.tobytes("png"))


class DocxExtractor:
    extensions = (".docx",)

    async def extract(self, data: bytes, *, filename: str) -> ExtractedDocument:
        import docx

        try:
            document = docx.Document(io.BytesIO(data))
        except Exception as exc:
            raise ValidationError("The DOCX file could not be read.") from exc

        sections: list[ExtractedSection] = []
        heading: str | None = None
        buffer: list[str] = []

        def flush() -> None:
            if buffer:
                text = "\n".join(buffer).strip()
                if text:
                    sections.append(ExtractedSection(text=text, section=heading))
                buffer.clear()

        for paragraph in document.paragraphs:
            text = (paragraph.text or "").strip()
            if not text:
                continue
            style = (getattr(paragraph.style, "name", "") or "").lower()
            if style.startswith("heading") or style == "title":
                flush()
                heading = collapse_whitespace(text)[:255]
                buffer.append(text)
            else:
                buffer.append(text)
        flush()

        for table_index, table in enumerate(document.tables):
            rows: list[str] = []
            for row in table.rows:
                cells = [collapse_whitespace(cell.text) for cell in row.cells]
                if any(cells):
                    rows.append(" | ".join(cells))
            if rows:
                sections.append(
                    ExtractedSection(text="\n".join(rows), section=f"Table {table_index + 1}")
                )

        if not sections:
            raise ValidationError(
                "The DOCX file contains no readable text.", code="empty_document"
            )
        properties = document.core_properties
        return ExtractedDocument(
            sections=sections,
            metadata={
                "paragraph_count": len(document.paragraphs),
                "heading": heading,
                "table_count": len(document.tables),
                "file_metadata": _file_metadata(
                    title=properties.title,
                    author=properties.author,
                    subject=properties.subject,
                    keywords=properties.keywords,
                    language=properties.language,
                    created=properties.created,
                    modified=properties.modified,
                ),
            },
        )


class TextExtractor:
    extensions = (".txt", ".md", ".markdown")

    async def extract(self, data: bytes, *, filename: str) -> ExtractedDocument:
        text = _decode_text(data).replace("\r\n", "\n").replace("\r", "\n").strip()
        if not text:
            raise ValidationError("The text file is empty.", code="empty_document")
        return ExtractedDocument(
            sections=[ExtractedSection(text=text)], metadata={"encoding": "text"}
        )


class CsvExtractor:
    extensions = (".csv",)
    rows_per_section = 100

    async def extract(self, data: bytes, *, filename: str) -> ExtractedDocument:
        import pandas as pd

        last_error: Exception | None = None
        frame = None
        for encoding in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
            try:
                frame = pd.read_csv(io.BytesIO(data), encoding=encoding, dtype=str, keep_default_na=False)
                break
            except UnicodeDecodeError as exc:
                last_error = exc
            except pd.errors.EmptyDataError as exc:
                raise ValidationError("The CSV file is empty.", code="empty_document") from exc
            except pd.errors.ParserError as exc:
                last_error = exc
                break
        if frame is None:
            raise ValidationError(
                "The CSV file could not be parsed.", details={"error": str(last_error)[:200]}
            )

        frame = frame.fillna("")
        columns = [str(column) for column in frame.columns]
        sections: list[ExtractedSection] = []
        total_rows = len(frame)
        for start in range(0, total_rows, self.rows_per_section):
            block = frame.iloc[start : start + self.rows_per_section]
            lines: list[str] = [f"Columns: {', '.join(columns)}"]
            for offset, (_, row) in enumerate(block.iterrows(), start=start + 1):
                pairs = ", ".join(
                    f"{column}: {str(row[column]).strip()}"
                    for column in columns
                    if str(row[column]).strip()
                )
                if pairs:
                    lines.append(f"Row {offset}: {pairs}")
            if len(lines) > 1:
                sections.append(
                    ExtractedSection(
                        text="\n".join(lines),
                        section=f"rows {start + 1}-{min(start + self.rows_per_section, total_rows)}",
                    )
                )
        if not sections:
            raise ValidationError("The CSV file has no data rows.", code="empty_document")
        return ExtractedDocument(
            sections=sections,
            metadata={"row_count": total_rows, "columns": columns[:50]},
        )


class HtmlExtractor:
    extensions = (".html", ".htm")

    async def extract(self, data: bytes, *, filename: str) -> ExtractedDocument:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(_decode_text(data), "html.parser")
        for tag in soup(["script", "style", "noscript", "template"]):
            tag.decompose()

        title = soup.title.get_text(strip=True) if soup.title else None
        sections: list[ExtractedSection] = []
        heading: str | None = None
        buffer: list[str] = []

        def flush() -> None:
            if buffer:
                text = "\n".join(buffer).strip()
                if text:
                    sections.append(ExtractedSection(text=text, section=heading))
                buffer.clear()

        for element in soup.find_all(["h1", "h2", "h3", "h4", "p", "li", "td", "pre", "blockquote"]):
            text = collapse_whitespace(element.get_text(" ", strip=True))
            if not text:
                continue
            if element.name in ("h1", "h2", "h3", "h4"):
                flush()
                heading = text[:255]
                buffer.append(text)
            else:
                buffer.append(text)
        flush()

        if not soup.get_text(strip=True):
            raise ValidationError("The HTML file has no readable text.", code="empty_document")
        body_fallback = ""
        if not sections:
            body_fallback = collapse_whitespace(soup.get_text(" ", strip=True))
            sections.append(ExtractedSection(text=body_fallback))
        links = [str(anchor.get("href")) for anchor in soup.find_all("a") if anchor.get("href")]
        return ExtractedDocument(
            sections=sections,
            metadata={"title": title, "link_count": len(links), "links": links[:100]},
        )


class XlsxExtractor:
    extensions = (".xlsx",)
    rows_per_sheet_block = 100

    async def extract(self, data: bytes, *, filename: str) -> ExtractedDocument:
        import openpyxl

        try:
            workbook = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        except Exception as exc:
            raise ValidationError("The XLSX file could not be read.", code="xlsx_unreadable") from exc

        sections: list[ExtractedSection] = []
        sheet_names: list[str] = []
        total_rows = 0
        for worksheet in workbook.worksheets:
            sheet_names.append(worksheet.title)
            rows: list[str] = []
            row_count = 0
            for row in worksheet.iter_rows(values_only=True):
                cells = ["" if value is None else collapse_whitespace(str(value)) for value in row]
                if any(cells):
                    rows.append(" | ".join(cells))
                    row_count += 1
            total_rows += row_count
            if not rows:
                continue
            for start in range(0, len(rows), self.rows_per_sheet_block):
                block = rows[start : start + self.rows_per_sheet_block]
                sections.append(
                    ExtractedSection(
                        text="\n".join(block),
                        section=f"Sheet: {worksheet.title} rows {start + 1}-{start + len(block)}",
                    )
                )
        workbook.close()

        if not sections:
            raise ValidationError("The XLSX file contains no readable cells.", code="empty_document")
        return ExtractedDocument(
            sections=sections,
            metadata={
                "sheet_names": sheet_names,
                "sheet_count": len(sheet_names),
                "row_count": total_rows,
                "file_metadata": _file_metadata(
                    title=getattr(workbook.properties, "title", None),
                    author=getattr(workbook.properties, "creator", None),
                    subject=getattr(workbook.properties, "subject", None),
                    created=getattr(workbook.properties, "created", None),
                    modified=getattr(workbook.properties, "modified", None),
                ),
            },
        )


class PptxExtractor:
    extensions = (".pptx",)

    async def extract(self, data: bytes, *, filename: str) -> ExtractedDocument:
        try:
            from pptx import Presentation
        except ImportError as exc:  # pragma: no cover - dependency installed
            raise ValidationError("python-pptx is required to read PPTX files.") from exc

        try:
            presentation = Presentation(io.BytesIO(data))
        except Exception as exc:
            raise ValidationError("The PPTX file could not be read.", code="pptx_unreadable") from exc

        sections: list[ExtractedSection] = []
        for index, slide in enumerate(presentation.slides, start=1):
            lines: list[str] = []
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
                    for paragraph in shape.text_frame.paragraphs:
                        text = collapse_whitespace(paragraph.text or "")
                        if text:
                            lines.append(text)
                if getattr(shape, "has_table", False) and shape.has_table:
                    for row in shape.table.rows:
                        cells = [collapse_whitespace(cell.text or "") for cell in row.cells]
                        if any(cells):
                            lines.append(" | ".join(cells))
            if slide.has_notes_slide:
                notes = collapse_whitespace(slide.notes_slide.notes_text_frame.text or "")
                if notes:
                    lines.append(f"Notes: {notes}")
            if lines:
                sections.append(
                    ExtractedSection(text="\n".join(lines), page_number=index, section=f"Slide {index}")
                )

        if not sections:
            raise ValidationError("The PPTX file contains no readable text.", code="empty_document")
        return ExtractedDocument(
            sections=sections,
            metadata={
                "slide_count": len(presentation.slides),
                "table_count": sum(
                    1
                    for slide in presentation.slides
                    for shape in slide.shapes
                    if getattr(shape, "has_table", False) and shape.has_table
                ),
                "file_metadata": _file_metadata(
                    title=presentation.core_properties.title,
                    author=presentation.core_properties.author,
                    subject=presentation.core_properties.subject,
                    keywords=presentation.core_properties.keywords,
                    language=presentation.core_properties.language,
                    created=presentation.core_properties.created,
                    modified=presentation.core_properties.modified,
                ),
            },
        )


class JsonExtractor:
    extensions = (".json",)

    async def extract(self, data: bytes, *, filename: str) -> ExtractedDocument:
        text = _decode_text(data)
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValidationError(
                "The JSON file could not be parsed.", code="json_unreadable", details={"error": str(exc)[:200]}
            ) from exc

        flattened: list[str] = []

        def walk(value: Any, prefix: str = "") -> None:
            if isinstance(value, dict):
                for key, item in value.items():
                    walk(item, f"{prefix}.{key}" if prefix else str(key))
            elif isinstance(value, list):
                for index, item in enumerate(value):
                    walk(item, f"{prefix}[{index}]")
            else:
                rendered = "" if value is None else str(value)
                if rendered.strip():
                    flattened.append(f"{prefix}: {rendered}" if prefix else rendered)

        walk(parsed)
        body = "\n".join(flattened) if flattened else json.dumps(parsed, indent=2, ensure_ascii=False)
        if not body.strip():
            raise ValidationError("The JSON file is empty.", code="empty_document")
        return ExtractedDocument(
            sections=[ExtractedSection(text=body)],
            metadata={
                "top_level_type": type(parsed).__name__,
                "value_count": len(flattened),
            },
        )


_ALL_EXTRACTORS: tuple[type[Any], ...] = (
    PdfExtractor,
    DocxExtractor,
    TextExtractor,
    CsvExtractor,
    HtmlExtractor,
    XlsxExtractor,
    PptxExtractor,
    JsonExtractor,
)

SUPPORTED_EXTRACT_EXTENSIONS: tuple[str, ...] = tuple(
    extension for extractor in _ALL_EXTRACTORS for extension in extractor.extensions
)


def get_extractor(extension: str, *, ocr: OcrEngine | None = None) -> Any:
    """Return the extractor for *extension*."""
    normalized = extension.lower() if extension.startswith(".") else f".{extension.lower()}"
    for extractor_type in _ALL_EXTRACTORS:
        if normalized in extractor_type.extensions:
            if extractor_type is PdfExtractor:
                return PdfExtractor(ocr=ocr)
            return extractor_type()
    raise UnsupportedMediaTypeError(
        f"No text extractor exists for '{normalized}'.",
        details={"supported": list(SUPPORTED_EXTRACT_EXTENSIONS)},
    )


async def extract_text(
    extension: str, data: bytes, *, filename: str, ocr: OcrEngine | None = None
) -> ExtractedDocument:
    """Convenience wrapper used by the pipeline."""
    extractor = get_extractor(extension, ocr=ocr)
    return await extractor.extract(data, filename=filename)


def extension_of(filename: str) -> str:
    return Path(filename).suffix.lower()


__all__ = [
    "SUPPORTED_EXTRACT_EXTENSIONS",
    "CsvExtractor",
    "DocxExtractor",
    "ExtractedDocument",
    "ExtractedSection",
    "HtmlExtractor",
    "JsonExtractor",
    "NullOcrEngine",
    "OcrEngine",
    "PdfExtractor",
    "PptxExtractor",
    "TesseractOcrEngine",
    "TextExtractor",
    "XlsxExtractor",
    "extension_of",
    "extract_text",
    "get_extractor",
]
