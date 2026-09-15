"""A small wrapper around the Ollama chat API.

Each agent owns one system instruction and one temperature. The wrapper
records how long each call took and how many tokens it used so that the
notebook can report it.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

import ollama

DEFAULT_MODEL = "qwen2.5:7b"


@dataclass
class CallRecord:
    agent: str
    model: str
    seconds: float
    prompt_tokens: int | None
    completion_tokens: int | None


@dataclass
class LocalModel:
    model: str = DEFAULT_MODEL
    host: str | None = None
    num_ctx: int = 4096
    calls: list[CallRecord] = field(default_factory=list)

    def _client(self) -> ollama.Client:
        return ollama.Client(host=self.host) if self.host else ollama.Client()

    def chat_json(
        self,
        agent: str,
        system: str,
        user: str,
        schema: dict[str, Any] | None,
        temperature: float,
        seed: int = 7,
    ) -> dict[str, Any]:
        """One chat turn that must come back as a JSON object."""
        started = time.perf_counter()
        response = self._client().chat(
            model=self.model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            format=schema if schema is not None else "json",
            options={"temperature": temperature, "num_ctx": self.num_ctx, "seed": seed},
        )
        seconds = time.perf_counter() - started
        self.calls.append(
            CallRecord(
                agent=agent,
                model=self.model,
                seconds=seconds,
                prompt_tokens=response.get("prompt_eval_count"),
                completion_tokens=response.get("eval_count"),
            )
        )
        content = response["message"]["content"]
        try:
            return json.loads(content)
        except json.JSONDecodeError as error:
            raise ValueError(f"{agent} returned non-JSON: {content[:200]!r}") from error

    def chat_text(self, agent: str, system: str, user: str, temperature: float, seed: int = 7) -> str:
        started = time.perf_counter()
        response = self._client().chat(
            model=self.model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            options={"temperature": temperature, "num_ctx": self.num_ctx, "seed": seed},
        )
        self.calls.append(
            CallRecord(
                agent=agent,
                model=self.model,
                seconds=time.perf_counter() - started,
                prompt_tokens=response.get("prompt_eval_count"),
                completion_tokens=response.get("eval_count"),
            )
        )
        return response["message"]["content"]

    def total_seconds(self) -> float:
        return sum(call.seconds for call in self.calls)
