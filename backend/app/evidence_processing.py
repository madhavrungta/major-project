from __future__ import annotations

import os
import shutil
from io import BytesIO
from pathlib import Path
from typing import Any

from .documents import ExtractionError


class ExtractionDependencyError(ExtractionError):
    """Raised when an external OCR, media, or transcription dependency is unavailable."""


class InvalidMediaSignatureError(ValueError):
    """Raised when file bytes do not match the declared media extension."""


def validate_evidence_signature(filename: str, content: bytes) -> None:
    extension = Path(filename).suffix.lower()
    if extension == ".jpg" or extension == ".jpeg":
        if not content.startswith(b"\xff\xd8\xff"):
            raise InvalidMediaSignatureError("File content does not match a valid JPEG image signature.")
    elif extension == ".png":
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise InvalidMediaSignatureError("File content does not match a valid PNG image signature.")
    elif extension == ".webp":
        if len(content) < 12 or content[:4] != b"RIFF" or content[8:12] != b"WEBP":
            raise InvalidMediaSignatureError("File content does not match a valid WEBP image signature.")
    elif extension == ".heic":
        if len(content) < 12 or content[4:8] != b"ftyp" or content[8:12] not in {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}:
            raise InvalidMediaSignatureError("File content does not match a valid HEIC image signature.")
    elif extension == ".wav":
        if len(content) < 12 or content[:4] != b"RIFF" or content[8:12] != b"WAVE":
            raise InvalidMediaSignatureError("File content does not match a valid WAV audio signature.")
    elif extension == ".mp3":
        is_id3 = content.startswith(b"ID3")
        is_frame_sync = len(content) >= 2 and content[0] == 0xFF and (content[1] & 0xE0) == 0xE0
        if not (is_id3 or is_frame_sync):
            raise InvalidMediaSignatureError("File content does not match a valid MP3 audio signature.")
    elif extension in {".m4a", ".mp4", ".mov"}:
        if len(content) < 12 or content[4:8] not in {b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"}:
            raise InvalidMediaSignatureError("File content does not match a valid MP4/M4A/MOV media container signature.")


def inspect_evidence(filename: str, content: bytes) -> dict[str, Any]:
    extension = Path(filename).suffix.lower()
    kind = "image" if extension in {".jpg", ".jpeg", ".png", ".webp", ".heic"} else "audio" if extension in {".wav", ".mp3", ".m4a"} else "video"
    metadata: dict[str, Any] = {
        "media_kind": kind,
        "byte_length": len(content),
        "content_credentials_marker_detected": b"c2pa" in content[:2_000_000].lower(),
        "content_credentials_verification": "not_available",
        "ai_generation_assessment": {
            "status": "not_assessed",
            "reason": "No validated media-authenticity detector is configured. File metadata cannot prove that media is authentic or AI-generated.",
        },
    }
    if kind == "image":
        try:
            from PIL import Image, ExifTags

            with Image.open(BytesIO(content)) as image:
                metadata["image"] = {"format": image.format, "width": image.width, "height": image.height}
                exif = image.getexif()
                if exif:
                    labels = {tag: label for tag, label in ExifTags.TAGS.items()}
                    selected = {"DateTime": "captured_at", "DateTimeOriginal": "captured_at_original", "Make": "camera_make", "Model": "camera_model", "Software": "software"}
                    metadata["image"]["exif"] = {
                        selected[labels[tag]]: str(value)[:300]
                        for tag, value in exif.items()
                        if tag in labels and labels[tag] in selected and isinstance(value, (str, int, float))
                    }
        except ImportError:
            metadata["image"] = {"metadata_reader": "Pillow is not installed."}
        except Exception:
            metadata["image"] = {"metadata_reader": "Image metadata could not be read."}
    return metadata


def resolve_tesseract_cmd() -> str | None:
    configured = os.environ.get("PROOFTRAIL_TESSERACT_CMD", "").strip()
    if configured and Path(configured).is_file():
        return configured
    found_on_path = shutil.which("tesseract")
    if found_on_path:
        return found_on_path
    candidates = (
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
        Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe",
    )
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def ocr_configured() -> bool:
    try:
        import pytesseract  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError:
        return False
    return resolve_tesseract_cmd() is not None


def local_ocr(content: bytes) -> str:
    try:
        import pytesseract
        from PIL import Image
    except ImportError as error:
        raise ExtractionDependencyError(
            "Image OCR needs Pillow, pytesseract, and the Tesseract OCR executable installed on this server."
        ) from error
    tesseract_cmd = resolve_tesseract_cmd()
    if not tesseract_cmd:
        raise ExtractionDependencyError(
            "Tesseract OCR executable is not installed on this server."
        )
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    try:
        image = Image.open(BytesIO(content))
    except Exception as error:
        raise ExtractionError("The image could not be opened for OCR.") from error
    try:
        text = pytesseract.image_to_string(image)
    except pytesseract.TesseractNotFoundError as error:
        raise ExtractionDependencyError(
            "Tesseract OCR executable is not installed on this server."
        ) from error
    except Exception as error:
        raise ExtractionError("The image could not be processed by the configured local OCR engine.") from error
    text = text.strip()
    if not text:
        raise ExtractionError("OCR completed but found no readable text in the image.")
    return text


def validate_transcript(value: str) -> str:
    cleaned = "\n".join(line.rstrip() for line in value.strip().splitlines()).strip()
    if len(cleaned) < 5:
        raise ExtractionError("The transcription provider returned too little readable text.")
    if len(cleaned) > 200_000:
        raise ExtractionError("The extracted transcript exceeds the 200,000 character storage limit.")
    return cleaned
