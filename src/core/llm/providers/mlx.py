"""
MLX provider implementation for Apple Silicon.

This module provides MLXProvider for interacting with MLX server (mlx-server)
which supports OpenAI-compatible API with special chat templates for models
like TranslateGemma.

Fork-only provider (not in upstream TranslateBookWithLLM), ported to the
upstream ``LLMProvider`` base: ``_send`` performs one attempt and the shared
request loop owns retries, 429 handling and context-overflow classification.
"""

from typing import Optional, Callable
import httpx

from ..base import LLMProvider, LLMRequest, LLMResponse
from ..exceptions import ProviderError
from ..policy import RetryPolicy
from ..utils.language import language_to_code

from src.config import OLLAMA_NUM_CTX


class MLXProvider(LLMProvider):
    """
    MLX provider for Apple Silicon local inference.

    Supports both standard OpenAI format and TranslateGemma special format.
    TranslateGemma requires content as an array with specific fields:
    - type: "text" or "image"
    - source_lang_code: ISO language code (e.g., "en", "zh")
    - target_lang_code: ISO language code
    - text: the text to translate (if type is "text")
    """

    DISPLAY_NAME = "MLX"
    ENDPOINT_FROM_REQUEST = True
    #: MLX-server error phrases that also mean "prompt too large".
    OVERFLOW_KEYWORDS = ("context_length", "maximum context", "token limit",
                         "too many tokens", "max_tokens", "context", "truncate")
    #: Local inference may be slow; never wait less than this per request.
    MIN_REQUEST_TIMEOUT = 600.0

    def __init__(self, api_endpoint: str, model: str, api_key: Optional[str] = None,
                 context_window: int = OLLAMA_NUM_CTX,
                 log_callback: Optional[Callable] = None,
                 retry_policy: Optional[RetryPolicy] = None,
                 temperature: Optional[float] = None):
        super().__init__(model, api_keys=api_key, provider_name="mlx",
                         retry_policy=retry_policy, temperature=temperature,
                         log_callback=log_callback)
        self.api_endpoint = self._normalize_endpoint(api_endpoint)
        self.context_window = context_window
        self._is_translategemma = "translategemma" in model.lower()
        self._is_qwen_thinking = any(k in model.lower() for k in ["qwen3", "qwen3.6", "qwen4", "qwq"])
        # MLX provider 使用自己的客户端，避免连接重用问题
        self._mlx_client = None

    async def _get_mlx_client(self) -> httpx.AsyncClient:
        """获取或创建 MLX 专用客户端"""
        if self._mlx_client is None:
            self._mlx_client = httpx.AsyncClient(
                limits=httpx.Limits(max_keepalive_connections=2, max_connections=5),
                timeout=httpx.Timeout(self.MIN_REQUEST_TIMEOUT, connect=60.0)
            )
        return self._mlx_client

    async def close(self):
        """关闭 MLX 客户端"""
        if self._mlx_client:
            await self._mlx_client.aclose()
            self._mlx_client = None
        # 同时关闭基类客户端
        await super().close()

    @staticmethod
    def _normalize_endpoint(endpoint: str) -> str:
        """Normalize API endpoint URL."""
        if not endpoint:
            return endpoint
        endpoint = endpoint.rstrip('/')
        if endpoint.endswith('/v1/chat/completions'):
            return endpoint
        if endpoint.endswith('/v1'):
            return endpoint + '/chat/completions'
        return endpoint

    def _build_messages(self, prompt: str, system_prompt: Optional[str] = None) -> list:
        """
        Build messages array for the API request.

        For TranslateGemma models, use special format with content array.
        For other models, use standard OpenAI format.
        """
        if self._is_translategemma:
            # TranslateGemma requires special format
            # Parse language codes from prompt if in format <<<source>>>xxx<<<target>>>yyy<<<text>>>zzz
            if "<<<source>>>" in prompt and "<<<target>>>" in prompt and "<<<text>>>" in prompt:
                parts = prompt.split("<<<")
                source_lang = "en"
                target_lang = "zh"
                text = prompt

                for i, part in enumerate(parts):
                    if part.startswith("source>>>"):
                        source_lang = part.split(">>>")[1].strip()
                    elif part.startswith("target>>>"):
                        target_lang = part.split(">>>")[1].strip()
                    elif part.startswith("text>>>"):
                        text = part.split(">>>", 1)[1].strip()

                # Convert language names to ISO codes if needed
                source_code = language_to_code(source_lang)
                target_code = language_to_code(target_lang)

                # Debug output
                if self.log_callback:
                    self.log_callback("mlx_debug", f"Building TranslateGemma request: source={source_lang}->{source_code}, target={target_lang}->{target_code}")

                return [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "source_lang_code": source_code,
                                "target_lang_code": target_code,
                                "text": text
                            }
                        ]
                    }
                ]
            else:
                # Strategy 2: Extract content from <SOURCE_TEXT>...</SOURCE_TEXT> tags (EPUB format)
                # Also detect language from system prompt or user prompt
                source_lang = "en"
                target_lang = "zh"
                text_to_translate = prompt

                # Check for <SOURCE_TEXT>...</SOURCE_TEXT> format
                if "<SOURCE_TEXT>" in prompt and "</SOURCE_TEXT>" in prompt:
                    start_idx = prompt.find("<SOURCE_TEXT>") + len("<SOURCE_TEXT>")
                    end_idx = prompt.find("</SOURCE_TEXT>")
                    if end_idx > start_idx:
                        text_to_translate = prompt[start_idx:end_idx].strip()

                        # Try to extract languages from the prompt content
                        prompt_lower = prompt.lower()

                        # Detect source language
                        for lang_name, lang_code in [
                            ("english", "en"), ("chinese", "zh"), ("french", "fr"),
                            ("german", "de"), ("spanish", "es"), ("japanese", "ja"),
                            ("korean", "ko"), ("russian", "ru"), ("italian", "it"),
                            ("portuguese", "pt"), ("arabic", "ar"), ("hindi", "hi")
                        ]:
                            # Check for patterns like "Translate English to Chinese" or "from English to Chinese"
                            if f"translate {lang_name} to" in prompt_lower or f"from {lang_name} to" in prompt_lower:
                                source_lang = lang_code
                                break

                        # Detect target language
                        for lang_name, lang_code in [
                            ("chinese", "zh"), ("english", "en"), ("french", "fr"),
                            ("german", "de"), ("spanish", "es"), ("japanese", "ja"),
                            ("korean", "ko"), ("russian", "ru"), ("italian", "it"),
                            ("portuguese", "pt"), ("arabic", "ar"), ("hindi", "hi")
                        ]:
                            # Check for patterns like "to Chinese" or "into Chinese"
                            if f"to {lang_name}" in prompt_lower or f"into {lang_name}" in prompt_lower:
                                target_lang = lang_code
                                break

                        # Debug output
                        if self.log_callback:
                            self.log_callback("mlx_debug", f"Extracted from <SOURCE_TEXT>: source={source_lang}, target={target_lang}, text_length={len(text_to_translate)}")

                # Convert language names to ISO codes
                source_code = language_to_code(source_lang)
                target_code = language_to_code(target_lang)

                return [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "source_lang_code": source_code,
                                "target_lang_code": target_code,
                                "text": text_to_translate
                            }
                        ]
                    }
                ]
        else:
            # Standard OpenAI format for non-TranslateGemma models
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})
            return messages

    def _strip_thinking(self, text: str) -> str:
        """去除 Qwen thinking 输出，保留翻译内容"""
        import re
        # Try to find translation after thinking block
        patterns = [
            r'^Thinking Process:.*?\n\n(.*)',
            r'^<think()>.*?</think()>\s*(.*)',
        ]
        for pat in patterns:
            m = re.match(pat, text, re.DOTALL)
            if m:
                return m.group(1).strip()
        return ""

    def _clean_model_artifacts(self, text: str) -> str:
        """清理模型生成的多余标签和产物。

        核心策略：找到翻译标记后的内容，只保留含中日韩文字的行，
        丢弃所有纯英文的思考/验证行。
        """
        if not text:
            return text

        import re

        # Step 1: 移除已知标签
        text = re.sub(r'<end_of_turn>', '', text)
        text = re.sub(r'<eos>', '', text)
        text = re.sub(r'<\|im_end\|>', '', text)
        text = re.sub(r'<think\b[^>]*.*?</think\s*>?', '', text, flags=re.DOTALL)
        text = re.sub(r'<thinking>.*?</thinking>', '', text, flags=re.DOTALL)
        text = re.sub(r'</?TRANSLATION>', '', text, flags=re.IGNORECASE)

        # Step 2: 找到翻译内容的起始位置
        cut_pos = 0
        for marker in [
            r'\n\s*Translation\s*:',
            r'\n\s*翻译\s*[:：]',
            r'<TRANSLATION>',
            r'<翻译>',
        ]:
            m = re.search(marker, text, re.IGNORECASE)
            if m:
                cut_pos = m.end()
                break

        if cut_pos > 0:
            text = text[cut_pos:]

        # Step 3: 按行过滤 — 只保留含 CJK 字符的行，丢弃纯英文思考/验证行
        def _has_cjk(line: str) -> bool:
            for ch in line:
                cp = ord(ch)
                if (0x4E00 <= cp <= 0x9FFF or
                    0x3400 <= cp <= 0x4DBF or
                    0x3040 <= cp <= 0x309F or
                    0x30A0 <= cp <= 0x30FF or
                    0xAC00 <= cp <= 0xD7AF or
                    0xFF00 <= cp <= 0xFFEF):
                    return True
            return False

        # 验证模式：以这些开头的行即使是中英混合也要丢弃
        verification_prefixes = (
            '- line', '- Line', '- check', '- Check',
            'check:', 'Check:', 'verify:', 'Verify:',
            'note:', 'Note:', 'let me', 'Let me',
            "let's", "Let's", 'all translat',
        )

        lines = text.split('\n')
        kept = []
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            # 跳过验证/检查行
            if any(stripped.lower().startswith(vp.lower()) for vp in verification_prefixes):
                continue
            # 跳过纯数字列表思考行 (如 "1. **Analyze**")
            if re.match(r'\d+\.\s+\*\*', stripped):
                continue
            # 跳过 bullet 思考行 (如 "- **Analyze**", "- 股票 (gǔ piào) = stock")
            if re.match(r'[-*]\s+', stripped):
                # bullet 行即使含中文也跳过（验证/注释性质）
                continue
            # 保留含 CJK 字符的行
            if _has_cjk(stripped):
                kept.append(line)
        return '\n'.join(kept).strip()

    async def _send(self, request: LLMRequest) -> LLMResponse:
        """Perform one request against the local MLX server."""
        headers = {"Content-Type": "application/json"}
        api_key = request.api_key or self.api_key
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        # Build messages with appropriate format
        messages = self._build_messages(request.prompt, request.system_prompt)

        # Qwen thinking models with prefill need more tokens for translation output
        # 增加 max_tokens 以确保有足够空间输出翻译结果（thinking可能占用1000+ tokens）
        max_tokens = 4096 if self._is_qwen_thinking else 1024

        temperature = self.temperature if self.temperature is not None \
            else (0.7 if self._is_qwen_thinking else 0.0)

        payload = {
            "model": request.model or self.model,
            "messages": messages,
            "stream": False,
            "max_tokens": max_tokens,
            "repetition_penalty": 1.1 if self._is_qwen_thinking else 1.0,
            "frequency_penalty": 0.3 if self._is_qwen_thinking else 0.0,
            "temperature": temperature,
        }

        client = await self._get_mlx_client()
        # 本地推理可能很慢：保持旧的 600s 下限
        timeout = max(request.timeout or 0.0, self.MIN_REQUEST_TIMEOUT)
        response = await client.post(
            self.api_endpoint,
            json=payload,
            headers=headers,
            timeout=timeout,
        )
        response.raise_for_status()  # the shared loop classifies HTTP failures

        response_json = response.json()
        message = response_json.get("choices", [{}])[0].get("message", {})

        # 方案 D：检查 reasoning_content 字段（零误判）
        reasoning_content = message.get("reasoning_content")
        response_text = message.get("content", "")

        # 如果有 reasoning_content，记录到日志
        if reasoning_content:
            self._log("mlx_thinking_detected",
                      f"🧠 Thinking content detected ({len(reasoning_content)} chars)")

        # Clean up model-generated artifacts
        response_text = self._clean_model_artifacts(response_text)

        # Detect Qwen thinking mode leakage — prefill failed, retry
        if self._is_qwen_thinking and response_text.startswith("Thinking Process:"):
            max_attempts = self.effective_retry_policy().max_attempts
            if request.attempt + 1 < max_attempts:
                self._log("mlx_thinking_leak",
                          f"⚠️ Thinking leaked (attempt {request.attempt + 1}/{max_attempts}), retrying...")
                raise ProviderError(
                    "the model returned its thinking process instead of a translation",
                    retryable=True,
                    safe_message="the model returned its thinking process instead of a translation",
                )
            # Last attempt: try to extract any translation after thinking
            response_text = self._strip_thinking(response_text)

        # Extract token usage if available
        usage = response_json.get("usage", {})
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)

        return LLMResponse(
            content=response_text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            context_used=prompt_tokens + completion_tokens,
            context_limit=self.context_window,
            was_truncated=False
        )

    def extract_translation(self, response: str) -> Optional[str]:
        """
        Extract translation from response.

        For TranslateGemma models, the response is already the translation
        without any tags, so we return it directly after cleaning.

        For Qwen thinking models with assistant prefill, the response may lack
        the opening <TRANSLATION> tag (since it was in the prefill). Handle this
        by prepending the tag before extraction.

        For other MLX models, fall back to standard tag extraction.

        Args:
            response: Raw LLM response

        Returns:
            Extracted translation or None if not found
        """
        if not response:
            return None

        # For TranslateGemma, the response is already the translation
        # Just clean it and return
        if self._is_translategemma:
            cleaned = self._clean_model_artifacts(response)
            if cleaned and cleaned.strip():
                return cleaned.strip()

        # For Qwen thinking models, handle multiple output formats
        if self._is_qwen_thinking:
            from src.config import TRANSLATE_TAG_IN, TRANSLATE_TAG_OUT
            import re

            cleaned = self._clean_model_artifacts(response)

            # Try standard extraction first (with <TRANSLATION> tags)
            result = self._extractor.extract(cleaned)
            if result:
                return result

            # If extraction failed, check for "Translation:" format (Qwen thinking mode)
            # Qwen often outputs "Translation:" followed by content instead of tags
            translation_pattern = r'(?:Translation:|翻译:)?\s*(.*?)(?=$\n*\d+\.|\n*\Z)'
            translation_match = re.search(translation_pattern, cleaned, re.DOTALL)
            if translation_match:
                extracted = translation_match.group(1).strip()
                if extracted and len(extracted) > 10:  # Ensure we got actual content
                    return extracted

            # If extraction failed, check if we need to add the opening tag
            if TRANSLATE_TAG_OUT in cleaned and TRANSLATE_TAG_IN not in cleaned:
                return self._extractor.extract(TRANSLATE_TAG_IN + cleaned)

            # No tags at all - return cleaned content directly
            if cleaned and cleaned.strip():
                return cleaned.strip()
            return None

        # For other models, use standard tag extraction
        return self._extractor.extract(response)

    async def get_model_context_size(self) -> int:
        """Return configured context size."""
        return self.context_window
