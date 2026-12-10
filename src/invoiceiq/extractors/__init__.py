"""Extractor registry. Every extractor exposes `name`, `label` and `extract(document, text) -> Invoice`."""

from __future__ import annotations

from typing import Protocol

from ..ingest import Document
from ..schema import Invoice
from .llm import AnthropicExtractor, ExtractionError, OpenAIExtractor
from .rules import RuleBasedExtractor


class Extractor(Protocol):
    name: str
    label: str

    def extract(self, document: Document, text: str) -> Invoice: ...


EXTRACTORS = {
    "rules": RuleBasedExtractor,
    "openai": OpenAIExtractor,
    "anthropic": AnthropicExtractor,
}


def get_extractor(name: str, **options) -> Extractor:
    try:
        cls = EXTRACTORS[name]
    except KeyError:
        raise ValueError(f"Unknown extractor '{name}'. Choose from: {', '.join(EXTRACTORS)}") from None
    if cls is RuleBasedExtractor:
        return cls()
    return cls(**options)


__all__ = [
    "EXTRACTORS", "AnthropicExtractor", "ExtractionError", "Extractor",
    "OpenAIExtractor", "RuleBasedExtractor", "get_extractor",
]
