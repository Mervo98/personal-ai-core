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
_TOOL_CALL = re.compile(r"<tool_call>.*?</tool_call>\s*", re.S)
_TOOL_CALL_OPEN = re.compile(r"<tool_call>.*", re.S)

# Anti-boucle de repetition (les modeles abliterated y sont sensibles).
_ANTI_REPEAT = {
    "repeat_penalty": 1.15,
    "frequency_penalty": 0.4,
    "presence_penalty": 0.2,
}


class LLMError(RuntimeError):
    pass


@dataclass
class Completion:
    text: str
    model: str
    tool_calls: list[dict] | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    timings: dict = field(default_factory=dict)


class LLM(Protocol):
    model_name: str

    def chat(self, messages: list[dict], *, max_tokens: int, temperature: float,
             on_token: Callable[[str], None] | None = None) -> Completion: ...

    def decide(self, messages: list[dict], *, max_tokens: int, temperature: float,
               tools: list[dict]) -> Completion: ...


class OpenAICompatibleLLM:
    def __init__(self, base_url: str, model_name: str, api_key: str, timeout: float = 600.0,
                 client: httpx.Client | None = None):
        self.model_name = model_name
        self._client = client or httpx.Client(base_url=base_url, timeout=httpx.Timeout(timeout, connect=5.0))
        self._headers = {"Authorization": f"Bearer {api_key}"}

    def _extract_timings(self, timings: dict) -> dict:
        return {k: timings[k] for k in ("prompt_per_second", "predicted_per_second", "prompt_ms", "predicted_ms")
                if k in timings}

    def decide(self, messages, *, max_tokens, temperature, tools) -> Completion:
        payload = {
            "model": self.model_name,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "tools": tools,
            "chat_template_kwargs": {"enable_thinking": False},
            **_ANTI_REPEAT,
        }
        try:
            r = self._client.post("/v1/chat/completions", json=payload, headers=self._headers)
            if r.status_code != 200:
                detail = r.text[:200] if r.text else ""
                raise LLMError(f"Serveur LLM : HTTP {r.status_code}. {detail}")
            data = r.json()
        except httpx.HTTPError as exc:
            raise LLMError("Serveur LLM injoignable ou trop lent.") from exc

        choice = data["choices"][0]["message"]
        usage = data.get("usage") or {}
        timings = data.get("timings") or {}

        content = _THINK.sub("", choice.get("content") or "").strip()
        tool_calls = None
        if raw_tcs := choice.get("tool_calls"):
            tool_calls = []
            for tc in raw_tcs:
                fn = tc.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except (json.JSONDecodeError, TypeError):
                    args = {}
                tool_calls.append({
                    "id": tc.get("id") or f"call_{len(tool_calls)}",
                    "name": fn.get("name", ""),
                    "arguments": args,
                })

        return Completion(
            text=content,
            model=self.model_name,
            tool_calls=tool_calls,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            timings=self._extract_timings(timings),
        )

    def chat(self, messages, *, max_tokens, temperature, on_token=None) -> Completion:
        payload = {
            "model": self.model_name,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
            "chat_template_kwargs": {"enable_thinking": False},
            **_ANTI_REPEAT,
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
        text = _TOOL_CALL.sub("", text).strip()
        text = _TOOL_CALL_OPEN.sub("", text).strip()
        if not text:
            raise LLMError("Réponse vide du modèle.")
        return Completion(
            text=text,
            model=self.model_name,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            timings=self._extract_timings(timings),
        )


def get_llm() -> LLM:
    from core.config import llm_token, settings

    return OpenAICompatibleLLM(settings.llm_url, settings.llm_model_name, llm_token(), settings.llm_timeout_seconds)
