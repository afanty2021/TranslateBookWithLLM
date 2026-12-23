#!/usr/bin/env python3
"""End-to-end check: .env -> factory -> MLXProvider -> omlx Qwen4-35B-A3B-4bit.

Verifies that the configured provider builds from .env alone and that a real
translation request + extraction round-trip succeeds against the local omlx
server. Run: python3 scripts/test_omlx_qwen4_config.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env'))

import src.config as cfg
from src.core.llm.factory import create_llm_provider
from src.core.llm.provider_config import ProviderConfig


async def main() -> int:
    print("LLM_PROVIDER   :", os.getenv("LLM_PROVIDER"))
    print("MLX_MODEL      :", os.getenv("MLX_MODEL"))
    print("MLX_API_ENDPOINT:", os.getenv("MLX_API_ENDPOINT"))
    print("OLLAMA_NUM_CTX :", cfg.OLLAMA_NUM_CTX)

    provider = create_llm_provider(ProviderConfig(
        provider=os.getenv("LLM_PROVIDER", "mlx"),
        model=None,          # must fall back to MLX_MODEL from .env
        endpoint=None,       # must fall back to MLX_API_ENDPOINT from .env
        # ProviderConfig does not re-fill None from the environment (the
        # factory passes api_key through as-is), so the .env key is handed
        # over explicitly -- the same resolution the CLI's --mlx_api_key
        # default performs.
        api_key=cfg.MLX_API_KEY or None,
        context_window=cfg.OLLAMA_NUM_CTX,
    ))
    print("built provider :", type(provider).__name__, "| model:", provider.model,
          "| endpoint:", provider.api_endpoint)

    prompt = (
        "Translate the following text into Chinese. Wrap the result in "
        "<TRANSLATION></TRANSLATION> tags.\n\n"
        "<SOURCE_TEXT>Henri Poincaré was one of the greatest mathematicians of the "
        "late nineteenth century, a bit of an eccentric, but an astute operator."
        "</SOURCE_TEXT>"
    )
    response = await provider.generate(
        prompt,
        system_prompt="You are a professional translator. Output only the translation.",
        timeout=300,
    )
    if not response:
        print("❌ no response from provider")
        return 1

    print("-" * 60)
    print("raw content    :", response.content)
    extracted = provider.extract_translation(response.content)
    print("-" * 60)
    print("extracted      :", extracted)
    print(f"tokens         : prompt={response.prompt_tokens} "
          f"completion={response.completion_tokens}")
    await provider.close()

    if extracted and extracted.strip():
        print("✅ round-trip OK")
        return 0
    print("❌ extraction failed")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
