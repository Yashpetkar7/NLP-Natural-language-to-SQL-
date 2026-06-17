# 💬 TalkToData

**Ask questions in plain English, get answers from a database — safely.**

TalkToData is a teaching project that shows the full natural-language-to-SQL
journey over a small e-commerce SQLite database, and proves why a human should
still approve generated SQL before it runs.

It walks through three phases:

| Phase | What it does | Trade-off |
|-------|--------------|-----------|
| **A — Rule-based** | Hand-written keyword rules map English → SQL | Never hallucinates, but brittle and low coverage |
| **B — Hugging Face transformer** | A hosted (HF Router API, e.g. Qwen2.5-Coder) or local `transformers` model generates SQLite SQL from a schema-aware prompt | Flexible, but can hallucinate or be "valid-but-wrong" |
| **C — Guardrails + human approval** | Blocks unsafe SQL, warns on intent mismatch, requires human sign-off | **Recommended for production** |

> **The core lesson:** valid-looking SQL can still be wrong. The SQL review
> box is not decoration — it is the trust mechanism.

---

## 🗂️ Project structure

```
.
├── app.py                       # Streamlit UI (Ask / Dashboard / Schema / Deliverables)
├── requirements.txt
├── .env.example                 # Copy to .env to configure the HF model
├── .gitignore
├── src/talktodata/
│   ├── schema.py                # Single source of truth for tables/columns
│   ├── database.py              # Deterministic SQLite seeder
│   ├── questions.py             # The five assignment questions + gold SQL
│   ├── rules.py                 # Phase A: rule-based translation
│   ├── hf_model.py              # Phase B: Hugging Face generation (+ fallback)
│   ├── guardrails.py            # Phase C: hard blocks + soft warnings
│   └── sql_runner.py            # Re-validates, then executes read-only SQL
├── docs/
│   ├── PLAN_TEMPLATE.md         # Deliverable 1
│   └── TRUST_MEMO_TEMPLATE.md   # Deliverable 4
├── notebooks/
│   └── TalkToData_notebook_starter.ipynb   # Deliverable 2
└── tests/
    └── test_guardrails.py
```

## 🧱 Database schema

Five tables (Indian cities, D2C categories), deterministically seeded:

- `customers(id, name, city, signup_date, is_repeat)` — 60 rows
- `products(id, name, category, price)` — 25 rows
- `orders(id, customer_id, order_date, total_amount, city)` — 200 rows
- `order_items(id, order_id, product_id, quantity)` — 400 rows
- `returns(id, order_id, reason, return_date)` — 40 rows

Relationships: `orders.customer_id → customers.id`,
`order_items.order_id → orders.id`, `order_items.product_id → products.id`,
`returns.order_id → orders.id`.

---

## 🚀 Setup & run

**Prerequisites:** Python 3.10+.

```bash
# 1. (optional) create a virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# 2. install dependencies
pip install -r requirements.txt

# 3. (optional) configure the model
cp .env.example .env        # Windows: copy .env.example .env

# 4. build the database (also happens automatically on first app run)
python -m src.talktodata.database

# 5. run the app
streamlit run app.py
```

Then open the URL Streamlit prints (usually http://localhost:8501).

> **No GPU / slow internet?** Phase B automatically falls back to demo SQL for
> the five assignment questions if the Hugging Face model can't load, and
> clearly marks it as a fallback in the UI. Phases A and C work offline.

## ✅ Run the tests

```bash
pytest
```

The tests cover the guardrails: destructive SQL is blocked, every forbidden
keyword is rejected, unknown tables/columns are caught, string literals
containing keywords are *not* falsely blocked, and the intent warnings fire
correctly.

---

## 🤖 Hugging Face configuration

Phase B has **two backends**, tried in order. The first one available wins,
and the active backend is shown in the app sidebar:

```
HF Router API (hosted)  →  local transformers model  →  demo gold SQL
   (if HF_TOKEN set)        (if API unavailable)         (last resort)
```

So the app never hard-fails: if the API is down or out of credits it drops to
the small local model, and if that can't load it returns the demo SQL for the
five assignment questions (clearly marked as a fallback in the UI).

### Option 1 — Hugging Face Router API (recommended)

A hosted, OpenAI-compatible endpoint. Produces much better SQL than the tiny
local model and needs no GPU.

1. Create a token at <https://huggingface.co/settings/tokens> (role **Read** is
   enough for inference).
2. Put it in `.env`:

   ```env
   HF_TOKEN=hf_xxxxxxxxxxxxxxxxxxxxx
   HF_API_MODEL=Qwen/Qwen2.5-Coder-32B-Instruct
   ```

3. Restart the app. The sidebar shows **🤗 HF Router API active**.

Under the hood this uses the `openai` client pointed at the HF router:

```python
from openai import OpenAI
client = OpenAI(base_url="https://router.huggingface.co/v1", api_key=HF_TOKEN)
client.chat.completions.create(model=HF_API_MODEL, messages=[...])
```

| Variable | Default | Meaning |
|----------|---------|---------|
| `HF_TOKEN` | _(empty)_ | HF token; when set, the Router API is used |
| `HF_API_BASE_URL` | `https://router.huggingface.co/v1` | OpenAI-compatible endpoint |
| `HF_API_MODEL` | `Qwen/Qwen2.5-Coder-32B-Instruct` | Hosted chat model for SQL |

### Option 2 — Local transformers model (fallback)

Used automatically when `HF_TOKEN` is empty. Runs on CPU.

| Variable | Default | Meaning |
|----------|---------|---------|
| `HF_MODEL_ID` | `google/flan-t5-small` | Any seq2seq / text2text model |
| `HF_TASK` | `text2text-generation` | transformers pipeline task |
| `HF_DEVICE` | `-1` | `-1` = CPU, `0` = first GPU |
| `MAX_NEW_TOKENS` | `220` | Max tokens generated |

> **Note on transformers 5.x:** the `text2text-generation` pipeline task was
> removed in transformers 5.0. The app handles this automatically by falling
> back to loading the model directly via `AutoModelForSeq2SeqLM`, so the local
> backend works on both transformers 4.x and 5.x.

> **Security:** `.env` is gitignored — your `HF_TOKEN` is never committed. If a
> token is ever exposed, rotate it at the HF tokens page above.

---

## ☁️ Deploy on Streamlit Community Cloud

1. Push this repo to GitHub (see below).
2. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
3. **New app** → pick your repo/branch → main file `app.py` → **Deploy**.
4. In **Advanced settings → Secrets**, add your token so Phase B uses the
   Router API on the cloud too:

   ```toml
   HF_TOKEN = "hf_xxxxxxxxxxxxxxxxxxxxx"
   HF_API_MODEL = "Qwen/Qwen2.5-Coder-32B-Instruct"
   ```

> With `HF_TOKEN` set, the app uses the lightweight `openai` client and does
> **not** need `torch`/`transformers` at runtime — ideal for the free tier.
> Without it, the app still works via the local model / demo fallback.

## 🐙 Push to GitHub

```bash
git init
git add .
git commit -m "TalkToData: NL-to-SQL with guardrails and human approval"
git branch -M main
git remote add origin https://github.com/<your-username>/talktodata.git
git push -u origin main
```

---

## 📦 Deliverables checklist

- [ ] **Deliverable 1 — Plan:** fill in `docs/PLAN_TEMPLATE.md` (mapping table, predictions, trust sentence).
- [ ] **Deliverable 2 — Notebook:** run `notebooks/TalkToData_notebook_starter.ipynb` (all 3 phases, PREDICT→RUN→RECORD, hallucination demo, blocked dangerous query).
- [ ] **Deliverable 3 — Streamlit UI:** `streamlit run app.py`, demo a question → SQL → approval → answer.
- [ ] **Deliverable 4 — CEO memo:** finalize `docs/TRUST_MEMO_TEMPLATE.md` with a wrong-but-valid example.
- [ ] Tests pass: `pytest`.
- [ ] Repo pushed to GitHub.

## 🔒 Safety model (Phase C)

Every execution follows this sequence — generated SQL is **never** run
automatically:

```
question → generate SQL → guardrail validation → show SQL
        → human approves/edits → re-check guardrails → execute → show answer
```

Blocked operations: `DROP, DELETE, UPDATE, INSERT, ALTER, TRUNCATE, REPLACE,
CREATE, ATTACH, DETACH, VACUUM, PRAGMA`. Only a single read-only `SELECT`/`WITH`
query over known tables and columns is allowed.
