"""LLM text processing via OpenRouter."""

import sys
import time

from openai import OpenAI


def process_text(
    text: str,
    mode: dict,
    api_key: str,
    default_model: str = "anthropic/claude-sonnet-4.5",
) -> str:
    """Process transcribed text through an LLM based on the active mode.

    If the mode name is 'raw', returns the text unchanged.
    Otherwise streams from OpenRouter with the mode's system prompt.
    """
    if mode.get("name") == "raw":
        return text

    client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=api_key)
    model = mode.get("model") or default_model
    temperature = mode.get("temperature", 0)
    system_prompt = mode.get("system_prompt", "")

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": text})

    last_exc = None
    for attempt in range(3):
        try:
            stream = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=4096,
                stream=True,
            )
            chunks = []
            for chunk in stream:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    print(delta, end="", flush=True, file=sys.stderr)
                    chunks.append(delta)
            print(file=sys.stderr)
            return "".join(chunks).strip()
        except Exception as exc:
            last_exc = exc
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in (429, 502, 503) and attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise

    raise last_exc  # type: ignore[misc]
