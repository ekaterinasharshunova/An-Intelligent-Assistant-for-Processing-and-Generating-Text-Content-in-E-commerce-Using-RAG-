"""
Предварительная загрузка и проверка файлов Qwen для локального создания.

Запускаем из корня проекта:
    скрипты Python/prepare_qwen.py
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

from app.config import settings
from app.rag.qwen_client import QwenLocalChat


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare Qwen base model and adapter.")
    parser.add_argument(
        "--check-adapter-only",
        action="store_true",
        help="Only validate/copy the LoRA adapter without downloading the base model.",
    )
    parser.add_argument(
        "--local-dir",
        default=None,
        help=(
            "Where to store the base Qwen model. "
            "Default: C:\\qwen_base\\Qwen2.5-1.5B-Instruct if writable, "
            "otherwise the app ASCII cache."
        ),
    )
    args = parser.parse_args()

    QwenLocalChat._configure_ascii_cache_dirs()

    adapter_source = Path(settings.qwen_adapter_path).expanduser()
    if not adapter_source.is_absolute():
        adapter_source = (Path.cwd() / adapter_source).resolve()

    if not adapter_source.exists():
        raise SystemExit(
            f"Qwen adapter not found: {adapter_source}\n"
            "Set QWEN_ADAPTER_PATH to the unpacked final_model folder."
        )

    adapter_cache = QwenLocalChat._mirror_adapter_to_ascii_path(adapter_source)
    print(f"Adapter OK: {adapter_cache}")

    if args.check_adapter_only:
        print("Adapter check completed. Base model download skipped.")
        return

    try:
        from huggingface_hub import snapshot_download
    except ImportError as exc:
        raise SystemExit(
            "huggingface_hub is missing. Install Qwen dependencies first:\n"
            "pip install -r requirements-qwen.txt"
        ) from exc

    base_model = settings.qwen_base_model
    local_base = Path(base_model).expanduser()
    if local_base.exists():
        print(f"Base model is local: {local_base.resolve()}")
        return

    if args.local_dir:
        target = Path(args.local_dir).expanduser()
    else:
        preferred = Path(os.environ.get("SystemDrive", "C:") + "\\qwen_base\\Qwen2.5-1.5B-Instruct")
        try:
            preferred.mkdir(parents=True, exist_ok=True)
            target = preferred
        except OSError:
            target = Path(os.environ["HF_HOME"]) / "models" / "Qwen2.5-1.5B-Instruct"

    target = target.resolve()
    print(f"Downloading base model {base_model}...")
    print(f"Local dir: {target}")
    snapshot_download(
        repo_id=base_model,
        local_dir=target,
        resume_download=True,
    )
    print("Base model downloaded.")
    print("Add this line to .env:")
    print(f"QWEN_BASE_MODEL={target}")


if __name__ == "__main__":
    main()
