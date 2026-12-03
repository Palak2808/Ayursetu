"""Runtime configuration, read from environment variables (or a .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass
class Settings:
    db_path: Path = field(default_factory=lambda: Path(_env("AYUR_DB_PATH", str(ROOT / "data" / "ayursetu.db"))))
    index_dir: Path = field(default_factory=lambda: Path(_env("AYUR_INDEX_DIR", str(ROOT / "data" / "index"))))

    # LLM backend: "extractive" (no model, fully deterministic), "hf" (transformers), "ollama"
    llm_backend: str = field(default_factory=lambda: _env("AYUR_LLM_BACKEND", "extractive"))
    hf_model: str = field(default_factory=lambda: _env("AYUR_HF_MODEL", "bharatgenai/AyurParam"))
    hf_device: str = field(default_factory=lambda: _env("AYUR_HF_DEVICE", "auto"))
    ollama_url: str = field(default_factory=lambda: _env("AYUR_OLLAMA_URL", "http://localhost:11434"))
    ollama_model: str = field(default_factory=lambda: _env("AYUR_OLLAMA_MODEL", "hf.co/A-Aryam/AyurParam-GGUF:Q4_K_M"))
    max_new_tokens: int = field(default_factory=lambda: int(_env("AYUR_MAX_NEW_TOKENS", "300")))
    temperature: float = field(default_factory=lambda: float(_env("AYUR_TEMPERATURE", "0.0")))

    # Vector search (optional; needs chromadb + sentence-transformers)
    use_vectors: bool = field(default_factory=lambda: _env("AYUR_USE_VECTORS", "auto") != "off")
    embed_model: str = field(default_factory=lambda: _env("AYUR_EMBED_MODEL", "intfloat/multilingual-e5-small"))

    # Retrieval / grounding thresholds
    top_k: int = field(default_factory=lambda: int(_env("AYUR_TOP_K", "5")))
    min_query_coverage: float = field(default_factory=lambda: float(_env("AYUR_MIN_COVERAGE", "0.5")))
    min_vector_similarity: float = field(default_factory=lambda: float(_env("AYUR_MIN_VECTOR_SIM", "0.82")))
    # AyurParam has a 2048-token window; keep context well under it.
    max_context_chars: int = field(default_factory=lambda: int(_env("AYUR_MAX_CONTEXT_CHARS", "2200")))
    min_supported_ratio: float = field(default_factory=lambda: float(_env("AYUR_MIN_SUPPORTED", "0.7")))
    sentence_support_threshold: float = field(default_factory=lambda: float(_env("AYUR_SENTENCE_SUPPORT", "0.45")))
    # Only answer from expert-verified passages (recommended in production)
    verified_only: bool = field(default_factory=lambda: _env("AYUR_VERIFIED_ONLY", "false").lower() == "true")

    # Expert review endpoints are protected by this token
    admin_token: str = field(default_factory=lambda: _env("AYUR_ADMIN_TOKEN", "change-me"))


settings = Settings()
