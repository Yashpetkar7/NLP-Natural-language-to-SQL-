"""Phase B: Hugging Face transformer SQL generation.

Two backends, tried in order:

1. **Hugging Face Router API** (OpenAI-compatible) -- used when ``HF_TOKEN`` is
   set. Runs a large hosted chat model (default Kimi-K2) for high-quality SQL.
2. **Local transformers model** -- ``transformers.pipeline`` / seq2seq, used
   when there is no token or the API call fails.

If both backends are unavailable, we fall back to the gold SQL for the five
assignment questions and clearly mark that in the returned metadata (so a
reviewer never mistakes a canned answer for a real model generation).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from functools import lru_cache

try:  # load .env if python-dotenv is installed (no-op otherwise)
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # noqa: BLE001
    pass

from .questions import gold_sql_for
from .schema import schema_prompt_block

# --- local model config ---
HF_MODEL_ID = os.environ.get("HF_MODEL_ID", "google/flan-t5-small")
HF_TASK = os.environ.get("HF_TASK", "text2text-generation")
HF_DEVICE = int(os.environ.get("HF_DEVICE", "-1"))
MAX_NEW_TOKENS = int(os.environ.get("MAX_NEW_TOKENS", "220"))

# --- Hugging Face Router (hosted, OpenAI-compatible) config ---
HF_TOKEN = os.environ.get("HF_TOKEN", "")
HF_API_BASE_URL = os.environ.get("HF_API_BASE_URL", "https://router.huggingface.co/v1")
HF_API_MODEL = os.environ.get("HF_API_MODEL", "Qwen/Qwen2.5-Coder-32B-Instruct")


def api_available() -> bool:
    """True when a Router API token is configured."""
    return bool(HF_TOKEN)


@dataclass
class GenerationResult:
    sql: str
    source: str  # "model" | "fallback" | "error"
    model_id: str
    metadata: dict = field(default_factory=dict)

    @property
    def is_fallback(self) -> bool:
        return self.source != "model"


FEW_SHOT_EXAMPLES = [
    (
        "How many customers do we have?",
        "SELECT COUNT(*) AS total_customers FROM customers;",
    ),
    (
        "List the top 5 most expensive products.",
        "SELECT name, price FROM products ORDER BY price DESC LIMIT 5;",
    ),
    (
        "How many repeat customers do we have?",
        "SELECT COUNT(*) AS repeat_customers FROM customers WHERE is_repeat = 1;",
    ),
]


def build_prompt(question: str) -> str:
    """Schema-aware few-shot prompt that asks for SQLite SQL only."""
    lines = [
        "You are an expert that translates English questions into a single",
        "read-only SQLite SQL query. Use only the tables and columns below.",
        "Return only the SQL query, nothing else.",
        "",
        "Schema:",
        schema_prompt_block(),
        "",
        "Examples:",
    ]
    for q, sql in FEW_SHOT_EXAMPLES:
        lines.append(f"Q: {q}")
        lines.append(f"SQL: {sql}")
    lines.append("")
    lines.append(f"Q: {question}")
    lines.append("SQL:")
    return "\n".join(lines)


def build_chat_messages(question: str) -> list[dict]:
    """Chat-style messages for the Router API (system + few-shot + question)."""
    system = (
        "You translate English questions into a single, read-only SQLite SQL "
        "query for an e-commerce database. Use ONLY the tables and columns in "
        "the schema. Never write DROP, DELETE, UPDATE, INSERT, ALTER or any "
        "statement that changes data. Reply with ONLY the SQL query -- no "
        "explanation, no markdown fences.\n\nSchema:\n" + schema_prompt_block()
    )
    messages: list[dict] = [{"role": "system", "content": system}]
    for q, sql in FEW_SHOT_EXAMPLES:
        messages.append({"role": "user", "content": q})
        messages.append({"role": "assistant", "content": sql})
    messages.append({"role": "user", "content": question})
    return messages


@lru_cache(maxsize=1)
def _get_router_client():
    """OpenAI client pointed at the Hugging Face Router. Cached per process."""
    from openai import OpenAI  # imported lazily

    return OpenAI(base_url=HF_API_BASE_URL, api_key=HF_TOKEN)


def _generate_via_api(question: str) -> str:
    """Call the HF Router chat API and return raw model text."""
    client = _get_router_client()
    completion = client.chat.completions.create(
        model=HF_API_MODEL,
        messages=build_chat_messages(question),
        max_tokens=MAX_NEW_TOKENS,
        temperature=0,
    )
    return completion.choices[0].message.content or ""


@lru_cache(maxsize=1)
def _get_generator():
    """Build a text->text generator, cached for the process.

    Preferred path is ``transformers.pipeline`` (what the assignment asks for).
    Newer transformers releases (5.x) removed the ``text2text-generation`` task
    name, so if the pipeline call fails we transparently fall back to loading a
    seq2seq model directly. Either way the caller gets a ``generate(prompt)``
    callable plus a string describing which backend was used.
    """
    from transformers import pipeline  # imported lazily

    # 1. Try the pipeline with the configured task.
    try:
        pipe = pipeline(HF_TASK, model=HF_MODEL_ID, device=HF_DEVICE)

        def _gen(prompt: str) -> str:
            out = pipe(prompt, max_new_tokens=MAX_NEW_TOKENS, num_beams=4)
            return out[0].get("generated_text", "")

        return _gen, f"pipeline:{HF_TASK}"
    except Exception:  # noqa: BLE001 - fall back to a direct seq2seq model
        pass

    # 2. Direct seq2seq load (works across transformers versions).
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(HF_MODEL_ID)
    model = AutoModelForSeq2SeqLM.from_pretrained(HF_MODEL_ID)

    def _gen(prompt: str) -> str:
        inputs = tokenizer(
            prompt, return_tensors="pt", truncation=True, max_length=1024
        )
        output_ids = model.generate(
            **inputs, max_new_tokens=MAX_NEW_TOKENS, num_beams=4
        )
        return tokenizer.decode(output_ids[0], skip_special_tokens=True)

    return _gen, "seq2seq-direct"


def _clean_sql(text: str) -> str:
    """Pull a single SQL statement out of raw model text."""
    text = text.strip()
    # Strip code fences if the model added them.
    text = re.sub(r"^```(?:sql)?", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"```$", "", text).strip()
    # If the model echoed "SQL:" keep what follows.
    if "sql:" in text.lower():
        text = text[text.lower().rindex("sql:") + 4 :].strip()
    # Keep only up to the first statement terminator.
    if ";" in text:
        text = text[: text.index(";") + 1]
    return text.strip()


def generate_sql(question: str, allow_fallback: bool = True) -> GenerationResult:
    """Generate SQL for a question, preferring the Router API.

    Order: Hugging Face Router API (if HF_TOKEN set) -> local transformers
    model -> demo fallback gold SQL.
    """
    api_error: str | None = None

    # 1. Hugging Face Router API (hosted, high quality).
    if api_available():
        try:
            raw = _generate_via_api(question)
            sql = _clean_sql(raw)
            if not sql:
                raise ValueError("Router API returned empty SQL.")
            return GenerationResult(
                sql=sql,
                source="model",
                model_id=HF_API_MODEL,
                metadata={
                    "backend": f"hf-router:{HF_API_MODEL}",
                    "raw": raw,
                    "max_new_tokens": MAX_NEW_TOKENS,
                },
            )
        except Exception as exc:  # noqa: BLE001 - fall through to local model
            api_error = str(exc)

    # 2. Local transformers model.
    prompt = build_prompt(question)
    try:
        generate, backend = _get_generator()
        raw = generate(prompt)
        sql = _clean_sql(raw)
        if not sql:
            raise ValueError("Model returned empty SQL.")
        return GenerationResult(
            sql=sql,
            source="model",
            model_id=HF_MODEL_ID,
            metadata={
                "task": HF_TASK,
                "backend": backend,
                "raw": raw,
                "max_new_tokens": MAX_NEW_TOKENS,
                **({"api_error": api_error} if api_error else {}),
            },
        )
    except Exception as exc:  # noqa: BLE001 - we want any failure to fall back
        if api_error:
            exc = ValueError(f"Router API failed ({api_error}); local model failed ({exc})")
        if not allow_fallback:
            return GenerationResult(
                sql="",
                source="error",
                model_id=HF_MODEL_ID,
                metadata={"error": str(exc)},
            )
        gold = gold_sql_for(question)
        if gold is not None:
            return GenerationResult(
                sql=gold,
                source="fallback",
                model_id=HF_MODEL_ID,
                metadata={
                    "fallback_reason": str(exc),
                    "note": "Demo fallback gold SQL -- NOT generated by the model.",
                },
            )
        return GenerationResult(
            sql="",
            source="error",
            model_id=HF_MODEL_ID,
            metadata={
                "error": str(exc),
                "note": "Model unavailable and question not in the demo fallback set.",
            },
        )
