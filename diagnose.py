"""Быстрая самопроверка установки проекта."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def exists(path: str) -> str:
    return "OK" if (ROOT / path).exists() else "NO"


def module_status(name: str) -> str:
    return "OK" if importlib.util.find_spec(name) else "NO"


print(f"Python: {sys.version.split()[0]}")
print(f"Project root: {ROOT}")
print(f"app/main.py: {exists('app/main.py')}")
print(f"scripts/run_server.py: {exists('scripts/run_server.py')}")
print(f".env: {exists('.env')}")
print(f"requirements installed:")
for module in ["fastapi", "uvicorn", "langchain_chroma", "chromadb", "openpyxl"]:
    print(f"  {module}: {module_status(module)}")

provider = ""
env_path = ROOT / ".env"
if env_path.exists():
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("LLM_PROVIDER="):
            provider = line.split("=", 1)[1].strip().lower()
            break
print(f"LLM_PROVIDER: {provider or 'not set'}")

if provider == "qwen":
    for module in ["torch", "transformers", "peft", "safetensors", "accelerate"]:
        print(f"  {module}: {module_status(module)}")

    from app.config import settings

    adapter = Path(settings.qwen_adapter_path).expanduser()
    if not adapter.is_absolute():
        adapter = (ROOT / adapter).resolve()
    base = Path(settings.qwen_base_model).expanduser()

    print(f"QWEN_ADAPTER_PATH: {adapter} [{'OK' if adapter.exists() else 'NO'}]")
    print(f"QWEN_USE_ADAPTER: {settings.qwen_use_adapter}")
    print(f"QWEN_MAX_NEW_TOKENS: {settings.qwen_max_new_tokens}")
    print(f"QWEN_MAX_TIME_SECONDS: {settings.qwen_max_time_seconds}")
    print(f"QWEN_FALLBACK_ON_ERROR: {settings.qwen_fallback_on_error}")
    if base.exists():
        print(f"QWEN_BASE_MODEL local: {base.resolve()} [OK]")
    else:
        print(f"QWEN_BASE_MODEL repo/local: {settings.qwen_base_model}")

print("Done.")
