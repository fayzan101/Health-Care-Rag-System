import logging
from typing import Any, Dict, Optional

import torch

from app.config import settings

logger = logging.getLogger(__name__)


class GenerativeLLM:
    def __init__(self):
        self.backend: Optional[str] = None
        self.pipeline = None
        self.model = None
        self.tokenizer = None

    def load(self):
        if self.backend is not None:
            return

        if settings.use_quantized_llm and self._cuda_available():
            try:
                self._load_quantized_causal_lm()
                return
            except Exception as exc:
                logger.warning(
                    "Quantized 7B load failed (%s); falling back to %s",
                    exc,
                    settings.generative_fallback_model_name,
                )

        self._load_fallback_text2text()

    def _cuda_available(self) -> bool:
        if settings.llm_device == "cpu":
            return False
        return torch.cuda.is_available()

    def _load_quantized_causal_lm(self):
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

        logger.info(
            "Loading quantized generative model: %s (4-bit=%s)",
            settings.generative_model_name,
            settings.llm_load_in_4bit,
        )
        quantization_config = None
        if settings.llm_load_in_4bit:
            quantization_config = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_use_double_quant=True,
                bnb_4bit_compute_dtype=torch.float16,
            )

        self.tokenizer = AutoTokenizer.from_pretrained(
            settings.generative_model_name,
            trust_remote_code=True,
        )
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token

        self.model = AutoModelForCausalLM.from_pretrained(
            settings.generative_model_name,
            quantization_config=quantization_config,
            device_map=settings.llm_device,
            trust_remote_code=True,
            torch_dtype=torch.float16 if self._cuda_available() else torch.float32,
        )
        self.model.eval()
        self.backend = "quantized_causal_lm"
        logger.info("Quantized causal LM ready on backend=%s", self.backend)

    def _load_fallback_text2text(self):
        from transformers import pipeline

        logger.info("Loading fallback generative model: %s", settings.generative_fallback_model_name)
        self.pipeline = pipeline(
            "text2text-generation",
            model=settings.generative_fallback_model_name,
            max_new_tokens=settings.generative_max_tokens,
        )
        self.backend = "text2text_fallback"

    def generate(self, prompt: str, max_new_tokens: Optional[int] = None) -> str:
        self.load()
        tokens = max_new_tokens or settings.generative_max_tokens

        if self.backend == "quantized_causal_lm" and self.model and self.tokenizer:
            messages = [
                {
                    "role": "system",
                    "content": (
                        "You are a clinical documentation assistant. Answer using ONLY "
                        "the provided context. If the answer is not supported, say you "
                        "don't know based on the provided documents."
                    ),
                },
                {"role": "user", "content": prompt},
            ]
            if hasattr(self.tokenizer, "apply_chat_template"):
                input_text = self.tokenizer.apply_chat_template(
                    messages, tokenize=False, add_generation_prompt=True
                )
            else:
                input_text = prompt

            inputs = self.tokenizer(input_text, return_tensors="pt")
            if self._cuda_available():
                inputs = {key: value.to(self.model.device) for key, value in inputs.items()}

            with torch.no_grad():
                output_ids = self.model.generate(
                    **inputs,
                    max_new_tokens=tokens,
                    do_sample=False,
                    temperature=None,
                    top_p=None,
                )

            generated = output_ids[0][inputs["input_ids"].shape[1] :]
            return self.tokenizer.decode(generated, skip_special_tokens=True).strip()

        if self.pipeline:
            result = self.pipeline(prompt, max_new_tokens=tokens, do_sample=False)
            return (result[0].get("generated_text") or "").strip()

        return ""

    def health(self) -> Dict[str, Any]:
        return {
            "backend": self.backend,
            "quantized_enabled": settings.use_quantized_llm,
            "cuda_available": torch.cuda.is_available(),
            "model_name": (
                settings.generative_model_name
                if self.backend == "quantized_causal_lm"
                else settings.generative_fallback_model_name
            ),
        }


generative_llm = GenerativeLLM()
