"""DeepDeepBrain: local model, memory, retrieval and optional web research."""

from __future__ import annotations

import os
import re
from typing import Any, Callable, Dict, Iterable, List

from config import (
    HISTORY_MESSAGES,
    INDEX_PATH,
    MAX_NEW_TOKENS,
    MODEL_ID,
    env_flag,
)
from memory import SQLiteMemory
from rag import LocalRAG
from websearch import Research, bing_reachable, research

SYSTEM_PROMPT = (
    "You are DeepDeep, a private AI assistant running entirely on the user's own "
    "computer. Be accurate, clear and concise. If you do not know something, say "
    "so instead of inventing it. When reference context is provided, ground your "
    "answer in it and cite web sources with bracketed numbers like [1]."
)

WEB_HINTS = re.compile(
    r"\b(news|latest|today|tonight|yesterday|current|currently|weather|forecast|"
    r"price|prices|stock|score|scores|who won|release date|2025|2026|"
    r"look up|search for|search the web|browse|recommend|recommendation|"
    r"compare|comparison|versus|vs\.?|review|reviews)\b|"
    r"(最新|今天|今日|现在|实时|新闻|天气|价格|股价|比分|推荐|对比|比较|搜索|查一下)",
    re.IGNORECASE,
)


def needs_web(message: str) -> bool:
    return bool(WEB_HINTS.search(message))


class DeepDeepBrain:
    """Owns the model and the local services around it."""

    def __init__(self, db_path, index_path):
        self.db_path = db_path
        self.index_path = index_path
        self.memory = SQLiteMemory(db_path)
        self.rag = LocalRAG(index_path)
        self.tokenizer = None
        self.model = None
        self.device = self._pick_device()
        self.model_source = MODEL_ID
        self.web_enabled = env_flag("DEEPDEEP_ALLOW_WEB", True) and bing_reachable()

    @staticmethod
    def _pick_device() -> str:
        requested = os.getenv("DEEPDEEP_DEVICE", "").strip().lower()
        if requested:
            return requested
        try:
            import torch

            if torch.cuda.is_available():
                return "cuda"
            if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
                return "mps"
        except Exception:
            pass
        return "cpu"

    # -- model -----------------------------------------------------------------
    def load_model(self, allow_download: bool = False) -> None:
        if self.model is not None and self.tokenizer is not None:
            return
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        allow = allow_download and env_flag("DEEPDEEP_ALLOW_DOWNLOAD", True)
        source = self.model_source
        tokenizer = AutoTokenizer.from_pretrained(
            source, local_files_only=not allow
        )
        if self.device == "cpu":
            dtype = torch.float32
        elif self.device == "cuda":
            dtype = torch.float16
        else:
            dtype = torch.float16
        try:
            model = AutoModelForCausalLM.from_pretrained(
                source,
                dtype=dtype,
                low_cpu_mem_usage=True,
                local_files_only=not allow,
            )
        except TypeError:
            # older transformers releases only know the `torch_dtype` name
            model = AutoModelForCausalLM.from_pretrained(
                source,
                torch_dtype=dtype,
                low_cpu_mem_usage=True,
                local_files_only=not allow,
            )
        model.to(self.device)
        model.eval()
        self.tokenizer = tokenizer
        self.model = model

    def close(self) -> None:
        self.model = None
        self.tokenizer = None
        try:
            self.memory.close()
        except Exception:
            pass

    # -- memory ----------------------------------------------------------------
    def remember_fact(self, user_id: str, key: str, value: str) -> None:
        self.memory.set_fact(user_id, key, value)

    # -- context building ------------------------------------------------------
    @staticmethod
    def _attachment_block(attachments: Iterable[Dict[str, str]]) -> str:
        blocks = []
        for item in attachments:
            blocks.append(
                f"--- Attached file: {item['name']} ---\n{item['text']}"
            )
        return "\n\n".join(blocks)

    @staticmethod
    def _web_block(result: Research) -> str:
        lines = []
        for index, item in enumerate(result.results, start=1):
            snippet = item.text or item.snippet
            lines.append(
                f"[{index}] {item.title}\nURL: {item.url}\n{snippet}"
            )
        return "\n\n".join(lines)

    def _build_messages(
        self,
        user_id: str,
        conversation_id: str,
        message: str,
        stored_message: str,
        attachments: List[Dict[str, str]],
        web_result: Research | None,
        progress: Callable[[str], None] | None,
    ) -> List[Dict[str, str]]:
        facts = self.memory.facts(user_id)
        context_parts: List[str] = []
        if facts:
            context_parts.append(
                "Known facts about the user:\n"
                + "\n".join(f"- {key}: {value}" for key, value in facts.items())
            )

        if progress:
            progress("Searching local documents")
        chunks = self.rag.search(message)
        if chunks:
            context_parts.append(
                "Local document excerpts:\n"
                + "\n\n".join(
                    f"[{i}] ({doc['source']})\n{doc['text']}"
                    for i, doc in enumerate(chunks, start=1)
                )
            )

        if attachments:
            context_parts.append(
                "Files attached to this message:\n"
                + self._attachment_block(attachments)
            )

        if web_result and web_result.results:
            context_parts.append(
                "Web search results (cite with [1], [2], ...):\n"
                + self._web_block(web_result)
            )

        system = SYSTEM_PROMPT
        if context_parts:
            system += "\n\n" + "\n\n".join(context_parts)

        history = self.memory.conversation_messages(conversation_id, 200)
        # Drop the message currently being handled (already stored) - it is
        # appended once explicitly below. Keep the recent exchange window.
        if (
            history
            and history[-1]["role"] == "user"
            and history[-1]["content"] == stored_message
        ):
            history = history[:-1]
        recent = history[-HISTORY_MESSAGES:] if HISTORY_MESSAGES > 0 else []
        messages: List[Dict[str, str]] = [{"role": "system", "content": system}]
        for item in recent:
            messages.append({"role": item["role"], "content": item["content"]})
        messages.append({"role": "user", "content": message})
        return messages

    @staticmethod
    def _source_footer(result: Research) -> str:
        lines = []
        for index, item in enumerate(result.results, start=1):
            lines.append(f"[{index}] {item.title} - {item.url}")
        return "\n".join(lines)

    # -- chat ------------------------------------------------------------------
    def chat(
        self,
        user_id: str,
        conversation_id: str,
        message: str,
        attachments: Iterable[Dict[str, str]] | None = None,
        progress: Callable[[str], None] | None = None,
    ) -> str:
        if self.model is None or self.tokenizer is None:
            raise RuntimeError("The local model is not loaded")
        import torch

        attachment_list = list(attachments or [])
        forced_web = message.startswith("/web ")
        if forced_web:
            message = message[len("/web ") :].strip()
        if not message:
            message = "Summarize the attached files."

        stored = message
        if attachment_list:
            stored += "\n\nAttached files:\n" + "\n".join(
                f"- {item['name']}" for item in attachment_list
            )
        self.memory.add_message(user_id, conversation_id, "user", stored)

        web_result: Research | None = None
        if self.web_enabled and (forced_web or needs_web(message)):
            if progress:
                progress("Researching the web")
            web_result = research(message)
            if not web_result.results:
                web_result = None

        messages = self._build_messages(
            user_id,
            conversation_id,
            message,
            stored,
            attachment_list,
            web_result,
            progress,
        )
        prompt = self.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        if progress:
            progress("Generating answer")

        inputs = self.tokenizer(prompt, return_tensors="pt")
        inputs = {key: value.to(self.device) for key, value in inputs.items()}
        with torch.no_grad():
            output = self.model.generate(
                **inputs,
                max_new_tokens=MAX_NEW_TOKENS,
                do_sample=True,
                temperature=0.7,
                top_p=0.9,
                repetition_penalty=1.1,
                pad_token_id=self.tokenizer.eos_token_id,
            )
        generated = output[0][inputs["input_ids"].shape[1] :]
        reply = self.tokenizer.decode(generated, skip_special_tokens=True).strip()

        if web_result is not None:
            reply += "\n\nSources\n" + self._source_footer(web_result)

        self.memory.add_message(user_id, conversation_id, "assistant", reply)
        if progress:
            progress("Done")
        return reply
