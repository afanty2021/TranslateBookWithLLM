"""The Phase 1 quality gate (fork feature, EPUB_QUALITY_VALIDATION_ENABLED).

A structurally valid reply (placeholders intact, text survived) can still be
a mistranslation: echoed source, no target language, or a fraction of the
expected length. The gate validates the placeholder-free text and routes a
failed check to the next retry attempt; when every attempt fails, the
least-bad valid reply is kept.

No network: every LLM call is stubbed through
``chunk_fallback.generate_translation_request``.
"""
import pytest

import src.config as config_module
import src.core.epub.chunk_fallback as chunk_fallback
from src.core.epub.translation_metrics import TranslationMetrics
from src.core.epub.xhtml_translation_state import CHUNK_TRANSLATED

from tests.epub_engine_helpers import translate_chunk

EN = "He opened the door and walked slowly into the cold night air."
ZH = "他打开门，缓缓走进寒冷的夜色里。"
# Long enough to pass the upstream survival check, but still English - only
# the quality gate notices that a Chinese-target reply holds no Chinese.
EN_WRONG_LANG = EN + " It was a dark and windy night, darker than usual."


@pytest.fixture
def gate_on(monkeypatch):
    monkeypatch.setattr(config_module, "EPUB_QUALITY_VALIDATION_ENABLED", True)
    monkeypatch.setattr(config_module, "EPUB_TOKEN_ALIGNMENT_ENABLED", False)


@pytest.fixture
def gate_off(monkeypatch):
    monkeypatch.setattr(config_module, "EPUB_QUALITY_VALIDATION_ENABLED", False)
    monkeypatch.setattr(config_module, "EPUB_TOKEN_ALIGNMENT_ENABLED", False)


def _script(monkeypatch, *replies):
    """Stub the request core with a scripted list of replies; return the call log."""
    queue = list(replies)
    calls = []

    async def fake_request(*args, **kwargs):
        calls.append(args[0] if args else kwargs.get("text", ""))
        return queue.pop(0) if queue else None

    monkeypatch.setattr(chunk_fallback, "generate_translation_request", fake_request)
    return calls


# ---------------------------------------------------------------------------
# The gate in the ladder
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_quality_failure_costs_one_retry_then_passes(gate_on, monkeypatch):
    calls = _script(monkeypatch, EN_WRONG_LANG, ZH)

    stats = TranslationMetrics()
    result = await translate_chunk(EN, {}, [], stats, chunk_index=0,
                                   target_language="Chinese", max_retries=2)

    assert result == ZH
    assert len(calls) == 2
    assert stats.quality_issues == 1
    assert stats.successful_first_try == 0
    assert stats.successful_after_retry == 1
    assert stats.chunk_outcomes == {0: CHUNK_TRANSLATED}


@pytest.mark.asyncio
async def test_every_attempt_failing_keeps_the_least_bad_reply(gate_on, monkeypatch):
    calls = _script(monkeypatch, EN_WRONG_LANG, EN)

    stats = TranslationMetrics()
    result = await translate_chunk(EN, {}, [], stats, chunk_index=0,
                                   target_language="Chinese", max_retries=2)

    # Both replies are English for a Chinese target; the first one is kept
    # rather than dropping to the source text.
    assert result == EN_WRONG_LANG
    assert len(calls) == 2
    assert stats.quality_issues == 2
    assert stats.retry_attempts == 2
    assert stats.successful_first_try == 1
    assert stats.chunk_outcomes == {0: CHUNK_TRANSLATED}


@pytest.mark.asyncio
async def test_gate_disabled_accepts_the_first_valid_reply(gate_off, monkeypatch):
    calls = _script(monkeypatch, EN_WRONG_LANG)

    stats = TranslationMetrics()
    result = await translate_chunk(EN, {}, [], stats, chunk_index=0,
                                   target_language="Chinese", max_retries=2)

    assert result == EN_WRONG_LANG
    assert len(calls) == 1
    assert stats.quality_issues == 0


@pytest.mark.asyncio
async def test_gate_retries_placeholder_chunks_too(gate_on, monkeypatch):
    calls = _script(monkeypatch, f"[id0]{EN_WRONG_LANG}[id1]", f"[id0]{ZH}[id1]")

    stats = TranslationMetrics()
    result = await translate_chunk(
        f"[id0]{EN}[id1]", {"[id0]": "<p>", "[id1]": "</p>"}, [0, 1], stats,
        chunk_index=0, target_language="Chinese", max_retries=2)

    assert result == f"[id0]{ZH}[id1]"
    assert len(calls) == 2
    assert stats.quality_issues == 1
    assert stats.chunk_outcomes == {0: CHUNK_TRANSLATED}


# ---------------------------------------------------------------------------
# The validator itself
# ---------------------------------------------------------------------------

class TestValidator:
    def _validate(self, source, translated, target="Chinese"):
        from src.core.epub.translation_quality_validator import TranslationQualityValidator
        validator = TranslationQualityValidator(
            source_language="English", target_language=target)
        is_valid, issues = validator.validate_translation(source, translated)
        return is_valid, [issue.issue_type for issue in issues]

    def test_empty_translation_is_invalid(self):
        is_valid, types = self._validate(EN, "  ")
        assert not is_valid and types == ["empty"]

    def test_identical_output_is_not_translated(self):
        is_valid, types = self._validate(EN, EN, target="French")
        assert not is_valid and "not_translated" in types

    def test_missing_target_language_is_invalid(self):
        is_valid, types = self._validate(EN, EN, target="Chinese")
        assert not is_valid and "no_target_language" in types

    def test_a_good_translation_passes(self):
        is_valid, types = self._validate(EN, ZH)
        assert is_valid and types == []


def test_quality_issues_counter_round_trips():
    metrics = TranslationMetrics()
    metrics.quality_issues = 3
    restored = TranslationMetrics.from_dict(metrics.to_dict())
    assert restored.quality_issues == 3
