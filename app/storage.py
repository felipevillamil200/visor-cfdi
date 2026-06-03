from __future__ import annotations

from threading import Lock
from typing import Any


class InMemoryStore:
    def __init__(self) -> None:
        self._lock = Lock()
        self._documents: list[dict[str, Any]] = []
        self._errors: list[dict[str, str]] = []

    def add_documents(self, documents: list[dict[str, Any]]) -> None:
        with self._lock:
            self._documents.extend(documents)

    def add_errors(self, errors: list[dict[str, str]]) -> None:
        with self._lock:
            self._errors.extend(errors)

    def documents(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._documents)

    def errors(self) -> list[dict[str, str]]:
        with self._lock:
            return list(self._errors)

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        with self._lock:
            for document in self._documents:
                if document["id"] == document_id:
                    return dict(document)
        return None

    def clear(self) -> None:
        with self._lock:
            self._documents.clear()
            self._errors.clear()


store = InMemoryStore()

