"""Checks what we send to Groq and how we handle a retired model. No network or API key needed."""
from types import SimpleNamespace

import pytest

from app.llm import groq_client


@pytest.fixture
def groq(monkeypatch):
    """Fake Groq: records the request body and returns `status`."""
    fake = SimpleNamespace(status=200, text="", sent=[])

    def post(url, json, headers, timeout):
        fake.sent.append(json)
        return SimpleNamespace(
            status_code=fake.status,
            text=fake.text,
            headers={},
            raise_for_status=lambda: None,
            json=lambda: {"choices": [{"finish_reason": "stop", "message": {"content": '{"ok": true}'}}]},
        )

    monkeypatch.setattr(groq_client._session, "post", post)
    monkeypatch.setattr(groq_client.settings, "groq_api_key", "test-key")
    monkeypatch.setattr(groq_client.settings, "groq_cache_enabled", False)
    return fake


def test_gpt_oss_gets_room_to_reason(groq, monkeypatch):
    monkeypatch.setattr(groq_client.settings, "groq_model", "openai/gpt-oss-20b")
    monkeypatch.setattr(groq_client.settings, "groq_reasoning_effort", "low")
    monkeypatch.setattr(groq_client.settings, "groq_reasoning_extra_tokens", 600)

    assert groq_client.complete_json("hi", max_tokens=700) == {"ok": True}
    assert groq.sent[0]["reasoning_effort"] == "low"
    assert groq.sent[0]["max_completion_tokens"] == 1300


def test_other_models_get_no_reasoning_settings(groq, monkeypatch):
    monkeypatch.setattr(groq_client.settings, "groq_model", "some/other-model")

    groq_client.complete_json("hi", max_tokens=700)
    assert "reasoning_effort" not in groq.sent[0]
    assert "include_reasoning" not in groq.sent[0]
    assert groq.sent[0]["max_completion_tokens"] == 700


@pytest.mark.parametrize("status, body", [(404, "model_not_found"), (400, "model_decommissioned")])
def test_retired_model_gives_a_clear_error_without_retrying(groq, monkeypatch, status, body):
    monkeypatch.setattr(groq_client.settings, "groq_model", "llama-3.1-8b-instant")
    groq.status, groq.text = status, body

    with pytest.raises(groq_client.GroqModelError, match="llama-3.1-8b-instant"):
        groq_client.complete_json("hi")
    assert len(groq.sent) == 1
