import io
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path


class ExtractionError(ValueError):
    pass


@dataclass(frozen=True)
class Passage:
    reference: str
    text: str
    source_id: str | None = None
    embedding: list[float] | None = None
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ExtractedDocument:
    text: str
    passages: list[Passage]


def split_long_text(text: str, limit: int = 1400) -> list[str]:
    normalized = re.sub(r"\s+", " ", text).strip()
    if len(normalized) <= limit:
        return [normalized] if normalized else []
    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(sentence[index : index + limit] for index in range(0, len(sentence), limit))
            continue
        if current and len(current) + len(sentence) + 1 > limit:
            chunks.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks


def passages_from_paragraphs(paragraphs: list[tuple[str, str]], limit: int = 1400) -> ExtractedDocument:
    passages: list[Passage] = []
    full_text: list[str] = []
    for reference, paragraph in paragraphs:
        cleaned = re.sub(r"\s+", " ", paragraph).strip()
        if not cleaned:
            continue
        full_text.append(cleaned)
        chunks = split_long_text(cleaned, limit)
        for chunk_index, chunk in enumerate(chunks, start=1):
            chunk_reference = reference if len(chunks) == 1 else f"{reference}, section {chunk_index}"
            passages.append(Passage(reference=chunk_reference, text=chunk))
    if not passages:
        raise ExtractionError("No readable text was found. Scanned-document OCR is not available.")
    return ExtractedDocument(text="\n\n".join(full_text), passages=passages)


def extract_document(filename: str, content: bytes) -> ExtractedDocument:
    extension = Path(filename).suffix.lower()
    if extension in {".txt", ".md"}:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ExtractionError("Text files must use UTF-8 encoding.") from error
        paragraphs = [(f"Paragraph {index}", value) for index, value in enumerate(re.split(r"\n\s*\n", text), start=1)]
        return passages_from_paragraphs(paragraphs)
    if extension == ".pdf":
        try:
            import pymupdf

            with pymupdf.open(stream=content, filetype="pdf") as pdf:
                paragraphs = []
                for page_number, page in enumerate(pdf, start=1):
                    page_text = page.get_text("text")
                    for paragraph_number, paragraph in enumerate(re.split(r"\n\s*\n", page_text), start=1):
                        paragraphs.append((f"Page {page_number}, paragraph {paragraph_number}", paragraph))
                if not any(re.sub(r"\s+", " ", text).strip() for _, text in paragraphs):
                    from .evidence_processing import local_ocr, ocr_configured

                    if ocr_configured():
                        ocr_paragraphs: list[tuple[str, str]] = []
                        for page_number, page in enumerate(pdf, start=1):
                            pixmap = page.get_pixmap(dpi=200)
                            try:
                                ocr_text = local_ocr(pixmap.tobytes("png"))
                            except ExtractionError:
                                continue
                            for paragraph_number, paragraph in enumerate(re.split(r"\n\s*\n", ocr_text), start=1):
                                ocr_paragraphs.append((f"Page {page_number} (OCR), paragraph {paragraph_number}", paragraph))
                        if ocr_paragraphs:
                            paragraphs = ocr_paragraphs
        except ImportError as error:
            raise ExtractionError("PDF extraction is unavailable. Install the backend requirements and retry.") from error
        except Exception as error:
            raise ExtractionError("The PDF could not be opened or read.") from error
        return passages_from_paragraphs(paragraphs)
    if extension == ".docx":
        try:
            from docx import Document

            with zipfile.ZipFile(io.BytesIO(content)) as package:
                expanded_size = sum(entry.file_size for entry in package.infolist())
            if expanded_size > 50 * 1024 * 1024:
                raise ExtractionError("The DOCX expands beyond the 50 MB processing limit.")
            document = Document(io.BytesIO(content))
        except ImportError as error:
            raise ExtractionError("DOCX extraction is unavailable. Install the backend requirements and retry.") from error
        except ExtractionError:
            raise
        except Exception as error:
            raise ExtractionError("The DOCX file could not be opened or read.") from error
        paragraphs = [
            (f"Paragraph {index}", paragraph.text)
            for index, paragraph in enumerate(document.paragraphs, start=1)
        ]
        for table_index, table in enumerate(document.tables, start=1):
            for row_index, row in enumerate(table.rows, start=1):
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    paragraphs.append((f"Table {table_index}, row {row_index}", row_text))
        return passages_from_paragraphs(paragraphs)
    raise ExtractionError("Unsupported file type. Upload a PDF, DOCX, TXT, or Markdown file.")
