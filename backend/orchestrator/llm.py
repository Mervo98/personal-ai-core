"""Client de modèle de langage, interchangeable (ARCHITECTURE.md §15).

Parle le protocole « chat completions » compatible OpenAI, exposé par
llama.cpp (llama-server) aujourd'hui, et par vLLM ou un serveur GPU demain :
changer de modèle ou de machine = changer LLM_URL / LLM_MODEL_NAME.
"""
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

import httpx

_THINK = re.compile(r"<think>.*?</think>\s*", re.S)


class LLMError(RuntimeError):
    pass


@dataclass
class Completion:
    text: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    timings: dict = field(default_factory=dict)


class LLM(Protocol):
    model_name: str

    def chat(self, messages: list[dict], *, max_tokens: int, temperature: float,
             on_token: Callable[[str], None] | None = None) -> Completion: ...


class OpenAICompatibleLLM:
    def __init__(self, base_url: str, model_name: str, api_key: str, timeout: float = 600.0,
                 client: httpx.Client | None = None):
        self.model_name = model_name
        self._client = client or httpx.Client(base_url=base_url, timeout=httpx.Timeout(timeout, connect=5.0))
        self._headers = {"Authorization": f"Bearer {api_key}"}

    def chat(self, messages, *, max_tokens, temperature, on_token=None) -> Completion:
        payload = {
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
            # Qwen3.x : pas de « réflexion » à voix haute, trop coûteuse sur CPU.
            "chat_template_kwargs": {"enable_thinking": False},
        }
        parts: list[str] = []
        usage: dict = {}
        timings: dict = {}
        try:
            with self._client.stream("POST", "/v1/chat/completions", json=payload, headers=self._headers) as r:
                if r.status_code != 200:
                    raise LLMError(f"Serveur LLM : HTTP {r.status_code}.")
                for line in r.iter_lines():
                    if not line.startswith("data: ") or line.strip() == "data: [DONE]":
                        continue
                    data = json.loads(line[6:])
                    for choice in data.get("choices") or []:
                        delta = (choice.get("delta") or {}).get("content")
                        if delta:
                            parts.append(delta)
                            if on_token:
                                on_token(delta)
                    usage = data.get("usage") or usage
                    timings = data.get("timings") or timings
        except httpx.HTTPError as exc:
            raise LLMError("Serveur LLM injoignable ou trop lent.") from exc
        text = _THINK.sub("", "".join(parts)).strip()
        if not text:
            raise LLMError("Réponse vide du modèle.")
        return Completion(
            text=text,
            model=self.model_name,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            timings={k: timings[k] for k in ("prompt_per_second", "predicted_per_second", "prompt_ms", "predicted_ms")
                     if k in timings},
        )


def get_llm() -> LLM:
    from core.config import llm_token, settings

    return OpenAICompatibleLLM(settings.llm_url, settings.llm_model_name, llm_token(), settings.llm_timeout_seconds)
