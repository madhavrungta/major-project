import json
import os
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from . import config
from .documents import ExtractedDocument, Passage


_lock = threading.RLock()
_EMPTY_STORE: dict[str, list[dict[str, Any]]] = {
    "cases": [],
    "documents": [],
    "verification_results": [],
    "timeline_events": [],
    "timeline_revisions": [],
    "evidence": [],
    "evidence_custody_events": [],
    "evidence_reviews": [],
}


def ensure_data_dirs() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    (config.DATA_DIR / "uploads").mkdir(exist_ok=True)
    (config.DATA_DIR / "extracted").mkdir(exist_ok=True)


def _store_path() -> Path:
    return config.DATA_DIR / "store.json"


def _resolve_data_path(relative_path: str) -> Path:
    candidate = (config.DATA_DIR / relative_path).resolve()
    if config.DATA_DIR.resolve() not in candidate.parents:
        raise RuntimeError("The stored path is outside the configured data directory.")
    return candidate


def read_store() -> dict[str, list[dict[str, Any]]]:
    with _lock:
        ensure_data_dirs()
        path = _store_path()
        if not path.exists():
            return {key: list(value) for key, value in _EMPTY_STORE.items()}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError("The local data file could not be read safely.") from error
        if not isinstance(data, dict):
            raise RuntimeError("The local data file has an invalid structure.")
        for key in _EMPTY_STORE:
            data.setdefault(key, [])
            if not isinstance(data[key], list):
                raise RuntimeError("The local data file has an invalid structure.")
        return data


def write_store(data: dict[str, list[dict[str, Any]]]) -> None:
    with _lock:
        ensure_data_dirs()
        descriptor, temporary_name = tempfile.mkstemp(dir=config.DATA_DIR, prefix="store-", suffix=".tmp")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as temporary_file:
                json.dump(data, temporary_file, ensure_ascii=False, indent=2)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            Path(temporary_name).replace(_store_path())
        finally:
            temporary_path = Path(temporary_name)
            if temporary_path.exists():
                temporary_path.unlink()


@contextmanager
def store_transaction() -> Iterator[dict[str, list[dict[str, Any]]]]:
    with _lock:
        data = read_store()
        yield data
        write_store(data)


def write_upload(document_id: str, extension: str, content: bytes) -> str:
    ensure_data_dirs()
    relative_path = Path("uploads") / f"{document_id}{extension.lower()}"
    destination = config.DATA_DIR / relative_path
    temporary_path = destination.with_suffix(destination.suffix + ".tmp")
    temporary_path.write_bytes(content)
    temporary_path.replace(destination)
    return str(relative_path)


def write_extracted_document(document_id: str, extracted: ExtractedDocument) -> str:
    ensure_data_dirs()
    relative_path = Path("extracted") / f"{document_id}.json"
    destination = config.DATA_DIR / relative_path
    temporary_path = destination.with_suffix(".json.tmp")
    payload = {
        "text": extracted.text,
        "passages": [{"reference": passage.reference, "text": passage.text} for passage in extracted.passages],
    }
    temporary_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    temporary_path.replace(destination)
    return str(relative_path)


def read_extracted_document(relative_path: str) -> tuple[str, list[Passage]]:
    payload = json.loads(_resolve_data_path(relative_path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("passages"), list):
        raise RuntimeError("The extracted document has an invalid structure.")
    passages = [Passage(reference=item["reference"], text=item["text"]) for item in payload["passages"]]
    return str(payload.get("text", "")), passages


def remove_file(relative_path: str) -> None:
    candidate = _resolve_data_path(relative_path)
    if candidate.exists():
        candidate.unlink()
