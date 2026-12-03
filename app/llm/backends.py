"""LLM backends for AyurParam.

* ``hf``      – loads ``bharatgenai/AyurParam`` with Hugging Face Transformers (GPU recommended).
* ``ollama``  – calls a local Ollama server running a GGUF build of AyurParam (CPU friendly).
* ``extractive`` – no model at all; answers are composed directly from database fields.

AyurParam's documented context-QA template is ``<context> … <user> … <assistant>``
and its window is 2048 tokens, which is why the context assembler keeps prompts short.
"""
from __future__ import annotations

import json
import logging
import threading
import urllib.request
from typing import Protocol

from ..config import settings

log = logging.getLogger(__name__)


class Generator(Protocol):
    name: str

    def generate(self, prompt: str) -> str: ...


class HFAyurParam:
    name = "hf:" + settings.hf_model

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model = None
        self._tok = None

    def _load(self) -> None:
        import torch  # type: ignore
        from transformers import AutoModelForCausalLM, AutoTokenizer  # type: ignore

        log.info("Loading %s (first call can take a few minutes)…", settings.hf_model)
        self._tok = AutoTokenizer.from_pretrained(settings.hf_model, trust_remote_code=False)
        dtype = torch.bfloat16 if torch.cuda.is_available() else torch.float32
        self._model = AutoModelForCausalLM.from_pretrained(
            settings.hf_model, trust_remote_code=True, torch_dtype=dtype, device_map=settings.hf_device)
        self._model.eval()

    def generate(self, prompt: str) -> str:
        import torch  # type: ignore

        with self._lock:
            if self._model is None:
                self._load()
            inputs = self._tok(prompt, return_tensors="pt").to(self._model.device)
            sample = settings.temperature > 0
            kwargs = dict(max_new_tokens=settings.max_new_tokens, eos_token_id=self._tok.eos_token_id, use_cache=False,
                          do_sample=sample)
            if sample:
                kwargs.update(temperature=settings.temperature, top_k=50, top_p=0.95)
            with torch.no_grad():
                out = self._model.generate(**inputs, **kwargs)
            new_tokens = out[0][inputs["input_ids"].shape[1]:]
            return self._tok.decode(new_tokens, skip_special_tokens=True)


class OllamaAyurParam:
    def __init__(self) -> None:
        self.name = "ollama:" + settings.ollama_model

    def generate(self, prompt: str) -> str:
        body = json.dumps({
            "model": settings.ollama_model, "prompt": prompt, "raw": True, "stream": False,
            "options": {"temperature": settings.temperature, "num_predict": settings.max_new_tokens,
                        "stop": ["<user>", "<context>"]},
        }).encode()
        req = urllib.request.Request(settings.ollama_url.rstrip("/") + "/api/generate", data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as resp:
            return json.loads(resp.read())["response"]


def make_generator() -> Generator | None:
    backend = settings.llm_backend.lower()
    if backend == "hf":
        return HFAyurParam()
    if backend == "ollama":
        return OllamaAyurParam()
    return None  # extractive mode


def clean_output(text: str) -> str:
    """Trim anything the model emits after its answer (new turns, special tokens)."""
    for stop in ("<user>", "<context>", "<assistant>", "</actual_response>"):
        if stop in text:
            text = text.split(stop)[0]
    return text.replace("<actual_response>", "").strip()
