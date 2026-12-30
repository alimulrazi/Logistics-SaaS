"""Checks the request we send and how we read the reply. No network call, no API key."""
import json

import anthropic
import pytest

from app.ai.extraction import ClaudeExtractor, ExtractionError

try:
    import httpx2 as httpx  # used by newer anthropic SDKs
except ImportError:
    import httpx

REPLY = {
    "delivery_note_number": "DN-1", "job_reference": "AC-1003", "customer_name": None,
    "delivery_address": None, "delivery_date": "2026-12-29", "total_weight_kg": 1800,
    "received_by": None, "signature_present": True, "confidence": "high",
}


def fake_api(monkeypatch, stop_reason, text):
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": seen["model"],
            "content": [{"type": "text", "text": text}], "stop_reason": stop_reason,
            "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
        })

    real = anthropic.Anthropic
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: real(
        **(kw | {"api_key": "test", "http_client": httpx.Client(transport=httpx.MockTransport(handler))})))
    return seen


def test_sends_pdf_with_schema_and_parses_reply(monkeypatch):
    seen = fake_api(monkeypatch, "end_turn", json.dumps(REPLY))
    note = ClaudeExtractor().extract(b"%PDF-1.4", "application/pdf")
    assert note.job_reference == "AC-1003"
    assert seen["messages"][0]["content"][0]["type"] == "document"
    assert seen["output_config"]["format"]["type"] == "json_schema"
    assert "tools" not in seen


def test_truncated_or_refused_reply_is_a_failure(monkeypatch):
    fake_api(monkeypatch, "refusal", json.dumps(REPLY))
    with pytest.raises(ExtractionError):
        ClaudeExtractor().extract(b"text", "text/plain")
