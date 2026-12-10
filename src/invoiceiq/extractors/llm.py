"""LLM extractors: OpenAI and Anthropic (Claude).

Both read the OCR text and, when `use_vision` is on, the page images too,
which helps with tables, stamps and handwriting that OCR mangles. Output is
forced into the Invoice JSON schema and validated with Pydantic.
"""

from __future__ import annotations

import base64
import copy
import io
import json
import os

from pydantic import ValidationError

from ..ingest import Document
from ..schema import Invoice

MAX_VISION_PAGES = 3
MAX_TEXT_CHARS = 20_000

SYSTEM_PROMPT = """You extract structured data from invoices, bills and receipts.

Rules:
- Copy values exactly as printed. Never guess or invent a value: use null when a field is absent or unreadable.
- Dates: convert to YYYY-MM-DD. If the day/month order is ambiguous, prefer the vendor's country convention.
- Numbers: plain numbers without currency symbols or thousands separators (1234.5, not "$1,234.50").
- currency: the ISO 4217 code (USD, EUR, GBP, BDT, INR...), inferred from symbols if needed.
- discount: a positive number even if printed as negative.
- line_items: one entry per billed row, in printed order.
- Subtotal, tax, shipping, discount and total rows are not line items: put them in their own fields.
- If the document contains several invoices, extract the first one only."""


def _inline_refs(schema: dict) -> dict:
    """Replace $ref/$defs with inline definitions (some tool APIs reject refs)."""
    schema = copy.deepcopy(schema)
    defs = schema.pop("$defs", {})

    def resolve(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return resolve(copy.deepcopy(defs[node["$ref"].split("/")[-1]]))
            return {k: resolve(v) for k, v in node.items()}
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    return resolve(schema)


INVOICE_SCHEMA = _inline_refs(Invoice.model_json_schema())


def _png_b64(image, max_side: int = 2000) -> str:
    image = image.copy()
    image.thumbnail((max_side, max_side))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return base64.b64encode(buffer.getvalue()).decode()


def _user_prompt(text: str) -> str:
    return (
        "Extract the invoice fields.\n\n"
        f"OCR text (may contain recognition errors; trust the image when they disagree):\n"
        f"<ocr>\n{text[:MAX_TEXT_CHARS]}\n</ocr>"
    )


class ExtractionError(RuntimeError):
    pass


class OpenAIExtractor:
    name = "openai"
    label = "OpenAI"

    def __init__(self, api_key: str | None = None, model: str | None = None, use_vision: bool = True):
        from openai import OpenAI

        key = api_key or os.getenv("OPENAI_API_KEY")
        if not key:
            raise ExtractionError("OpenAI API key missing: set OPENAI_API_KEY or enter it in the sidebar.")
        self.client = OpenAI(api_key=key)
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.use_vision = use_vision

    def extract(self, document: Document, text: str) -> Invoice:
        content: list[dict] = [{
            "type": "text",
            "text": _user_prompt(text)
            + "\n\nReturn only a JSON object matching this JSON schema:\n"
            + json.dumps(INVOICE_SCHEMA),
        }]
        if self.use_vision:
            for page in document.pages[:MAX_VISION_PAGES]:
                content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{_png_b64(page)}"},
                })

        last_error: Exception | None = None
        for _ in range(2):  # one retry if the model returns malformed JSON
            response = self.client.chat.completions.create(
                model=self.model,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": content},
                ],
            )
            try:
                return Invoice.model_validate_json(response.choices[0].message.content or "")
            except ValidationError as exc:
                last_error = exc
        raise ExtractionError(f"Model output did not match the schema: {last_error}")


class AnthropicExtractor:
    name = "anthropic"
    label = "Anthropic Claude"

    def __init__(self, api_key: str | None = None, model: str | None = None, use_vision: bool = True):
        from anthropic import Anthropic

        key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise ExtractionError("Anthropic API key missing: set ANTHROPIC_API_KEY or enter it in the sidebar.")
        self.client = Anthropic(api_key=key)
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")
        self.use_vision = use_vision

    def extract(self, document: Document, text: str) -> Invoice:
        content: list[dict] = []
        if self.use_vision:
            for page in document.pages[:MAX_VISION_PAGES]:
                content.append({
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/png", "data": _png_b64(page)},
                })
        content.append({"type": "text", "text": _user_prompt(text)})

        # Forcing a tool call makes the model answer with arguments that follow the schema.
        response = self.client.messages.create(
            model=self.model,
            max_tokens=4096,
            temperature=0,
            system=SYSTEM_PROMPT,
            tools=[{
                "name": "record_invoice",
                "description": "Record the fields extracted from the invoice.",
                "input_schema": INVOICE_SCHEMA,
            }],
            tool_choice={"type": "tool", "name": "record_invoice"},
            messages=[{"role": "user", "content": content}],
        )
        for block in response.content:
            if block.type == "tool_use":
                try:
                    return Invoice.model_validate(block.input)
                except ValidationError as exc:
                    raise ExtractionError(f"Model output did not match the schema: {exc}") from exc
        raise ExtractionError("The model did not return invoice data.")
