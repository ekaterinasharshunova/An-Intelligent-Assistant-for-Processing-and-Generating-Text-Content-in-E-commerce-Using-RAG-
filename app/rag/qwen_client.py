"""
LangChain-совместимый клиент для локальной Qwen-модели.

Архив final_model содержит LoRA-адаптер, обученный поверх
Qwen/Qwen2.5-1.5B-Instruct. Этот модуль загружает базовую модель,
накладывает адаптер и предоставляет тот же интерфейс ainvoke/invoke,
который уже использует RAG-движок.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr


class QwenLocalChat(BaseChatModel):
    """Локальная Qwen-модель с LoRA-адаптером."""

    base_model: str = "Qwen/Qwen2.5-1.5B-Instruct"
    adapter_path: str = "../final_model/final_model"
    use_adapter: bool = False
    device: str = "auto"
    temperature: float = 0.35
    top_p: float = 0.9
    max_new_tokens: int = 350
    max_time_seconds: int = 180

    _tokenizer: Any = PrivateAttr(default=None)
    _model: Any = PrivateAttr(default=None)
    _torch: Any = PrivateAttr(default=None)

    @property
    def _llm_type(self) -> str:
        return "qwen-local"

    def _resolve_adapter_path(self) -> Path:
        path = Path(self.adapter_path).expanduser()
        if not path.is_absolute():
            path = (Path.cwd() / path).resolve()
        return path

    @staticmethod
    def _is_ascii_path(path: Path) -> bool:
        try:
            str(path).encode("ascii")
            return True
        except UnicodeEncodeError:
            return False

    @staticmethod
    def _ascii_cache_root() -> Path:
        candidates = [
            Path(os.environ.get("LOCALAPPDATA", "")) / "AI_Assistant_ECommerce",
            Path.home() / ".cache" / "AI_Assistant_ECommerce",
            Path(os.environ.get("SystemDrive", "C:") + "\\AI_Assistant_ECommerce_cache"),
        ]
        for candidate in candidates:
            if not str(candidate).strip():
                continue
            try:
                str(candidate).encode("ascii")
                candidate.mkdir(parents=True, exist_ok=True)
                return candidate
            except (OSError, UnicodeEncodeError):
                continue

        raise RuntimeError(
            "Не удалось создать ASCII-cache для Qwen. "
            "Переместите проект и модель в путь без кириллицы, например C:\\qwen_project."
        )

    @classmethod
    def _configure_ascii_cache_dirs(cls) -> None:
        cache_root = cls._ascii_cache_root()
        env_paths = {
            "HF_HOME": cache_root / "hf_home",
            "HF_HUB_CACHE": cache_root / "hf_home" / "hub",
            "HF_XET_CACHE": cache_root / "hf_home" / "xet",
            "TRANSFORMERS_CACHE": cache_root / "transformers",
            "TORCH_HOME": cache_root / "torch",
        }
        for key, value in env_paths.items():
            current = os.environ.get(key)
            if current and cls._is_ascii_path(Path(current)):
                continue
            value.mkdir(parents=True, exist_ok=True)
            os.environ[key] = str(value)

    @classmethod
    def _mirror_adapter_to_ascii_path(cls, source: Path) -> Path:
        if cls._is_ascii_path(source):
            return source

        target = cls._ascii_cache_root() / "qwen_adapter"
        target.mkdir(parents=True, exist_ok=True)
        manifest_path = target / ".source_manifest.json"

        source_files = [
            filepath
            for filepath in sorted(source.iterdir())
            if filepath.is_file()
        ]
        manifest = {
            "source": str(source),
            "files": [
                {
                    "name": filepath.name,
                    "size": filepath.stat().st_size,
                    "mtime_ns": filepath.stat().st_mtime_ns,
                }
                for filepath in source_files
            ],
        }

        current_manifest = None
        if manifest_path.exists():
            try:
                current_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                current_manifest = None

        if current_manifest != manifest:
            for filepath in target.iterdir():
                if filepath.is_file():
                    filepath.unlink()
            for filepath in source_files:
                shutil.copy2(filepath, target / filepath.name)
            manifest_path.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        return target

    def _load(self) -> None:
        if self._model is not None and self._tokenizer is not None:
            return

        self._configure_ascii_cache_dirs()

        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
        except ImportError as exc:
            raise RuntimeError(
                "Для LLM_PROVIDER=qwen установите зависимости: "
                "pip install -r requirements-qwen.txt"
            ) from exc

        adapter_path = self._resolve_adapter_path()
        if self.use_adapter and not adapter_path.exists():
            raise FileNotFoundError(
                f"Папка Qwen-адаптера не найдена: {adapter_path}. "
                "Распакуйте final_model.zip и укажите QWEN_ADAPTER_PATH в .env."
            )
        tokenizer_source = adapter_path if adapter_path.exists() else self.base_model
        if adapter_path.exists():
            adapter_path = self._mirror_adapter_to_ascii_path(adapter_path)
            tokenizer_source = adapter_path

        self._torch = torch
        print("Qwen: loading tokenizer...", flush=True)
        self._tokenizer = AutoTokenizer.from_pretrained(
            tokenizer_source,
            trust_remote_code=True,
        )

        requested_device = self.device.lower().strip()
        cuda_available = torch.cuda.is_available()
        torch_dtype = torch.float16 if cuda_available else torch.float32

        model_kwargs: dict[str, Any] = {
            "torch_dtype": torch_dtype,
            "trust_remote_code": True,
        }

        if requested_device == "auto" and cuda_available:
            model_kwargs["device_map"] = "auto"

        try:
            print(f"Qwen: loading base model from {self.base_model}...", flush=True)
            base = AutoModelForCausalLM.from_pretrained(self.base_model, **model_kwargs)
        except UnicodeEncodeError as exc:
            raise RuntimeError(
                "Qwen не смог загрузиться из-за не-ASCII символов в пути. "
                "Адаптер уже копируется в ASCII-cache автоматически; полностью "
                "перезапустите сервер. Если ошибка останется, укажите QWEN_BASE_MODEL "
                "и QWEN_ADAPTER_PATH в папках без кириллицы, например C:\\qwen_model."
            ) from exc
        except OSError as exc:
            raise RuntimeError(
                "Не удалось загрузить базовую модель Qwen. Архив final_model содержит "
                "только LoRA-адаптер, поэтому базовая модель Qwen/Qwen2.5-1.5B-Instruct "
                "должна быть скачана из HuggingFace при первом запуске или указана "
                "локальным путём в QWEN_BASE_MODEL. Проверьте интернет и выполните "
                "из корня проекта: python scripts\\prepare_qwen.py. Затем поставьте "
                "QWEN_BASE_MODEL=C:\\qwen_base\\Qwen2.5-1.5B-Instruct."
            ) from exc
        except Exception as exc:
            raise RuntimeError(
                f"Ошибка загрузки базовой Qwen-модели {self.base_model!r}: {exc}"
            ) from exc

        if requested_device != "auto":
            base = base.to(requested_device)
        elif not cuda_available:
            base = base.to("cpu")

        if self.use_adapter:
            try:
                print(f"Qwen: applying LoRA adapter from {adapter_path}...", flush=True)
                from peft import PeftModel

                model = PeftModel.from_pretrained(base, adapter_path)
            except Exception as exc:
                raise RuntimeError(
                    f"Базовая Qwen-модель загрузилась, но LoRA-адаптер не применился. "
                    f"Проверьте QWEN_ADAPTER_PATH={adapter_path}: {exc}"
                ) from exc
        else:
            print("Qwen: LoRA adapter disabled for faster CPU generation.", flush=True)
            model = base
        model.eval()
        self._model = model
        print("Qwen: model is ready.", flush=True)

    def _messages_to_prompt(self, messages: list[BaseMessage]) -> str:
        chat_messages = []
        for message in messages:
            if message.type == "system":
                role = "system"
            elif message.type == "ai":
                role = "assistant"
            else:
                role = "user"
            chat_messages.append({"role": role, "content": message.content})

        if hasattr(self._tokenizer, "apply_chat_template"):
            return self._tokenizer.apply_chat_template(
                chat_messages,
                tokenize=False,
                add_generation_prompt=True,
            )

        lines = [f"{item['role']}: {item['content']}" for item in chat_messages]
        lines.append("assistant:")
        return "\n\n".join(lines)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self._load()

        prompt = self._messages_to_prompt(messages)
        inputs = self._tokenizer(prompt, return_tensors="pt")

        model_device = getattr(self._model, "device", None)
        if model_device is not None:
            inputs = {key: value.to(model_device) for key, value in inputs.items()}

        temperature = float(kwargs.get("temperature", self.temperature))
        generation_kwargs = {
            "max_new_tokens": int(kwargs.get("max_new_tokens", self.max_new_tokens)),
            "do_sample": temperature > 0,
            "top_p": float(kwargs.get("top_p", self.top_p)),
            "eos_token_id": self._tokenizer.eos_token_id,
            "pad_token_id": self._tokenizer.eos_token_id,
            "repetition_penalty": 1.08,
            "no_repeat_ngram_size": 4,
        }
        max_time_seconds = int(kwargs.get("max_time_seconds", self.max_time_seconds))
        if max_time_seconds > 0:
            generation_kwargs["max_time"] = max_time_seconds
        if temperature > 0:
            generation_kwargs["temperature"] = temperature

        print(
            "Qwen: generating "
            f"max_new_tokens={generation_kwargs['max_new_tokens']} "
            f"max_time={generation_kwargs.get('max_time', 'off')}s...",
            flush=True,
        )
        with self._torch.inference_mode():
            output_ids = self._model.generate(**inputs, **generation_kwargs)
        print("Qwen: generation finished.", flush=True)

        prompt_length = inputs["input_ids"].shape[-1]
        generated_ids = output_ids[0][prompt_length:]
        text = self._tokenizer.decode(generated_ids, skip_special_tokens=True).strip()

        if stop:
            for stop_token in stop:
                if stop_token in text:
                    text = text.split(stop_token, 1)[0].strip()

        message = AIMessage(content=text)
        return ChatResult(generations=[ChatGeneration(message=message)])
