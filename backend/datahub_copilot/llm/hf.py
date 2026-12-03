"""Hugging Face backend: Qwen2.5-Coder-7B-Instruct (4-bit) + the DataHub Copilot LoRA adapter.

Requires a CUDA GPU (a single Kaggle/Colab T4 is enough) and ``pip install datahub-copilot[gpu]``.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import nullcontext
from pathlib import Path

from .base import GenerationParams

log = logging.getLogger(__name__)


def _dtype_kwarg() -> str:
    """`torch_dtype` was renamed `dtype` in transformers 4.56; use whichever this version expects."""
    import transformers

    major, minor = (int(x) for x in transformers.__version__.split(".")[:2])
    return "dtype" if (major, minor) >= (4, 56) else "torch_dtype"


class HFBackend:
    name = "hf"

    def __init__(self, base_model: str, adapter_path: str | None = None):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

        self._torch = torch
        self.base_model = base_model
        self.adapter_path = adapter_path
        self.has_adapter = bool(adapter_path)
        self._lock = threading.Lock()  # one generation at a time on a single GPU

        tokenizer_source = (
            adapter_path
            if adapter_path and (Path(adapter_path) / "tokenizer_config.json").exists()
            else base_model
        )
        self.tokenizer = AutoTokenizer.from_pretrained(tokenizer_source)
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token

        compute_dtype = (
            torch.bfloat16 if torch.cuda.is_available() and torch.cuda.is_bf16_supported() else torch.float16
        )
        load_kwargs: dict = {"device_map": "auto", _dtype_kwarg(): compute_dtype}
        if "bnb-4bit" not in base_model.lower():
            # Quantize the full-precision checkpoint on load (same NF4 + double-quant setup as the
            # Unsloth 4-bit base used for training). Loading the pre-quantized Unsloth checkpoint
            # breaks with recent transformers releases (shape-mismatch error on the packed weights).
            load_kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_use_double_quant=True,
                bnb_4bit_compute_dtype=compute_dtype,
            )
        log.info("Loading base model %s", base_model)
        model = AutoModelForCausalLM.from_pretrained(base_model, **load_kwargs)
        if adapter_path:
            from peft import PeftModel

            log.info("Loading LoRA adapter %s", adapter_path)
            model = PeftModel.from_pretrained(model, adapter_path)
        model.eval()
        self.model = model

    def stream(
        self,
        messages: list[dict[str, str]],
        params: GenerationParams,
        stop: threading.Event | None = None,
    ) -> Iterator[str]:
        from transformers import StoppingCriteria, StoppingCriteriaList, TextIteratorStreamer

        finished = threading.Event()  # set when the consumer goes away

        class _Stop(StoppingCriteria):
            def __call__(self, input_ids, scores, **kwargs) -> bool:  # noqa: ARG002
                return finished.is_set() or (stop is not None and stop.is_set())

        inputs = self.tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, return_tensors="pt", return_dict=True
        ).to(self.model.device)
        streamer = TextIteratorStreamer(
            self.tokenizer, skip_prompt=True, skip_special_tokens=True, timeout=300
        )
        do_sample = params.temperature > 0
        kwargs = dict(
            **inputs,
            streamer=streamer,
            max_new_tokens=params.max_new_tokens,
            do_sample=do_sample,
            repetition_penalty=params.repetition_penalty,
            stopping_criteria=StoppingCriteriaList([_Stop()]),
            pad_token_id=self.tokenizer.pad_token_id,
        )
        if do_sample:
            kwargs.update(temperature=params.temperature, top_p=params.top_p)

        adapter_ctx = (
            self.model.disable_adapter() if self.has_adapter and not params.use_adapter else nullcontext()
        )

        def run() -> None:
            with self._lock, adapter_ctx, self._torch.inference_mode():
                try:
                    self.model.generate(**kwargs)
                except Exception:  # surface errors to the consumer instead of hanging
                    log.exception("generation failed")
                    streamer.on_finalized_text("", stream_end=True)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        try:
            yield from streamer
        finally:
            finished.set()
            thread.join(timeout=5)
