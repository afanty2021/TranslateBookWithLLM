import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from src.core.llm.constants import CONTEXT_OVERFLOW_KEYWORDS, default_retry_wait


class TestLLMConstants:
    def test_keywords_is_list(self):
        assert isinstance(CONTEXT_OVERFLOW_KEYWORDS, list)
        assert len(CONTEXT_OVERFLOW_KEYWORDS) >= 10

    def test_keywords_all_lowercase(self):
        for kw in CONTEXT_OVERFLOW_KEYWORDS:
            assert kw == kw.lower(), f"Keyword not lowercase: {kw}"

    def test_default_retry_wait(self):
        assert default_retry_wait(0) == 4
        assert default_retry_wait(1) == 8
        assert default_retry_wait(3) == 32
        assert default_retry_wait(10) == 60  # capped

