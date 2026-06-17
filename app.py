"""TalkToData -- Streamlit NL-to-SQL app for an e-commerce SQLite database.

Run with:  streamlit run app.py

The app walks through three phases (A rule-based, B Hugging Face transformer,
C guardrails + human approval) and never executes generated SQL automatically.
"""

from __future__ import annotations

import os
import sys

import pandas as pd
import streamlit as st

# Make src/ importable when run as `streamlit run app.py`.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from talktodata.database import ensure_database  # noqa: E402
from talktodata.guardrails import intent_warnings, validate_sql  # noqa: E402
from talktodata.questions import FIVE_QUESTIONS  # noqa: E402
from talktodata.rules import translate as rule_translate  # noqa: E402
from talktodata.schema import (  # noqa: E402
    CATEGORIES,
    CITIES,
    GLOSSARY,
    RELATIONSHIPS,
    SCHEMA,
)
from talktodata.sql_runner import run_sql  # noqa: E402

st.set_page_config(page_title="TalkToData", page_icon="💬", layout="wide")

DB_PATH = ensure_database()


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _generate_sql(phase: str, question: str):
    """Return (sql, meta_lines) for the chosen phase."""
    meta: list[str] = []
    if phase.startswith("A"):
        res = rule_translate(question)
        if res.sql is None:
            meta.append(
                "❌ **No keyword rule matched this question.** This is expected — "
                "Phase A only handles pre-written patterns. **Switch to Phase B or "
                "Phase C** (sidebar) to let Qwen generate SQL for any phrasing."
            )
            return None, meta
        meta.append(f"Matched rule: `{res.matched_rule}` (confidence {res.confidence:.2f})")
        return res.sql, meta

    # Phase B and C both use the transformer.
    from talktodata.hf_model import generate_sql

    res = generate_sql(question)
    backend = res.metadata.get("backend", "n/a")
    meta.append(
        f"Model: `{res.model_id}` — source: **{res.source}** (backend: `{backend}`)"
    )
    if res.is_fallback:
        meta.append(
            "⚠️ This is a **demo fallback** (no live model was available), "
            "not a real model generation."
        )
    if res.metadata.get("fallback_reason"):
        meta.append(f"Fallback reason: `{res.metadata['fallback_reason']}`")
    if res.metadata.get("api_error"):
        meta.append(
            f"ℹ️ Router API unavailable, used local model instead: "
            f"`{res.metadata['api_error'][:160]}`"
        )
    if not res.sql:
        meta.append("Model produced no SQL. Try Phase A or rephrase.")
        return None, meta
    return res.sql, meta


def _render_warnings(question: str, sql: str) -> None:
    val = validate_sql(sql)
    if val.ok:
        st.success("✅ Guardrails: passed (single read-only query over known tables).")
    else:
        for e in val.errors:
            st.error(f"🚫 Guardrail block: {e}")

    for w in intent_warnings(question, sql):
        st.warning(f"⚠️ {w}")
    return val


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
st.sidebar.title("💬 TalkToData")
st.sidebar.caption("Natural language → SQL → answer, safely.")
phase = st.sidebar.radio(
    "Translation phase",
    [
        "A — Rule-based",
        "B — Hugging Face transformer",
        "C — Guardrails + human approval",
    ],
    index=2,
)
st.sidebar.markdown("---")

# Show which Phase B backend is active.
from talktodata.hf_model import (  # noqa: E402
    HF_API_MODEL,
    HF_MODEL_ID,
    api_available,
)

if api_available():
    st.sidebar.success(
        f"🤗 HF Router API active\n\n`{HF_API_MODEL}`\n\n"
        "_Used by Phase B & C only. Phase A is keyword rules (no AI)._"
    )
else:
    st.sidebar.info(
        f"Local model: `{HF_MODEL_ID}`\n\n"
        "Set `HF_TOKEN` in `.env` to use the hosted Router API for better SQL.\n\n"
        "_Used by Phase B & C only. Phase A is keyword rules (no AI)._"
    )

st.sidebar.markdown("---")
st.sidebar.markdown(
    "**Recommended for production: Phase C.**\n\n"
    "Valid-looking SQL can still be wrong, so the SQL review box is not "
    "decoration — it is the trust mechanism."
)
st.sidebar.markdown("**Try one of the five questions:**")
for q in FIVE_QUESTIONS:
    if st.sidebar.button(q.text, key=f"side_{q.key}"):
        st.session_state["question"] = q.text
        st.session_state.pop("proposed_sql", None)


# --------------------------------------------------------------------------
# Tabs
# --------------------------------------------------------------------------
tab_ask, tab_dash, tab_schema, tab_deliv = st.tabs(
    ["🧠 Ask", "📊 Dashboard", "🗂️ Schema", "📦 Deliverables"]
)

# ---------------------------- ASK TAB -------------------------------------
with tab_ask:
    st.header("Ask a question about the store")
    st.caption(f"Active phase: **{phase}**")

    # Be explicit about which engine the *selected* phase uses.
    if phase.startswith("A"):
        st.info(
            "🔧 **Phase A uses hand-written keyword rules — it does NOT call the "
            "AI model.** It only answers questions that match a rule, on purpose, "
            "to show how brittle rules are. For free-form questions answered by "
            "**Qwen**, switch to **Phase B** or **Phase C** in the sidebar."
        )
    elif api_available():
        st.caption(f"🤗 This phase generates SQL with **{HF_API_MODEL}** (HF Router API).")
    else:
        st.caption(f"🧠 This phase generates SQL with the local model **{HF_MODEL_ID}**.")

    question = st.text_area(
        "Your question in plain English",
        value=st.session_state.get("question", "How many repeat customers do we have?"),
        height=80,
        key="question",
    )

    # Clear any previously generated SQL if the phase or question changed, so
    # one phase never displays another phase's (or another question's) output.
    current_ctx = (phase, question)
    if st.session_state.get("gen_context") not in (None, current_ctx):
        for _k in ("proposed_sql", "edited_sql", "gen_meta", "ran"):
            st.session_state.pop(_k, None)
        st.session_state.pop("gen_context", None)

    if st.button("🔮 Generate SQL proposal", type="primary"):
        sql, meta = _generate_sql(phase, question)
        st.session_state["proposed_sql"] = sql or ""
        st.session_state["edited_sql"] = sql or ""
        st.session_state["gen_meta"] = meta
        st.session_state["gen_context"] = current_ctx
        st.session_state.pop("ran", None)

    if "gen_meta" in st.session_state:
        for line in st.session_state["gen_meta"]:
            st.markdown(line)

    if st.session_state.get("proposed_sql"):
        st.subheader("Review & edit the SQL")
        st.caption(
            "Read this before running. The machine proposed it; you are accountable for it."
        )
        # Value comes from session_state["edited_sql"] (set at generation time),
        # so a fresh proposal always replaces the previous box contents.
        edited_sql = st.text_area(
            "SQL to run",
            height=140,
            key="edited_sql",
        )

        # Phase A and B show guardrails as information; Phase C enforces approval.
        val = _render_warnings(question, edited_sql)

        if phase.startswith("C"):
            approved = st.checkbox("I reviewed the SQL and approve running it.")
            run_clicked = st.button(
                "✅ Approve & Run",
                disabled=not (approved and val.ok),
            )
            if run_clicked:
                st.session_state["ran"] = True
        else:
            st.info(
                "Phases A and B run without an approval gate so you can compare "
                "their raw output. Switch to Phase C for the safe human-in-the-loop flow."
            )
            if st.button("▶️ Run query"):
                st.session_state["ran"] = True

        if st.session_state.get("ran"):
            result = run_sql(edited_sql, DB_PATH)
            if not result.ok:
                st.error(result.error)
            else:
                df = result.dataframe
                st.subheader("Answer")
                if df.shape == (1, 1):
                    st.metric(df.columns[0], df.iloc[0, 0])
                st.dataframe(df, use_container_width=True)
                st.caption(f"{len(df)} row(s) returned.")

# -------------------------- DASHBOARD TAB ---------------------------------
with tab_dash:
    st.header("Store dashboard")

    def q(sql: str) -> pd.DataFrame:
        return run_sql(sql, DB_PATH).dataframe

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Customers", int(q("SELECT COUNT(*) c FROM customers")["c"][0]))
    c2.metric("Orders", int(q("SELECT COUNT(*) c FROM orders")["c"][0]))
    rev = float(q("SELECT SUM(total_amount) s FROM orders")["s"][0])
    c3.metric("Revenue (INR)", f"{rev:,.0f}")
    c4.metric("Returns", int(q("SELECT COUNT(*) c FROM returns")["c"][0]))

    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("Revenue by city")
        city_df = q(
            "SELECT city, ROUND(SUM(total_amount)) revenue FROM orders "
            "GROUP BY city ORDER BY revenue DESC"
        ).set_index("city")
        st.bar_chart(city_df)
    with col_b:
        st.subheader("Orders over time (monthly)")
        ts = q(
            "SELECT substr(order_date,1,7) month, COUNT(*) orders FROM orders "
            "GROUP BY month ORDER BY month"
        ).set_index("month")
        st.line_chart(ts)

    col_c, col_d = st.columns(2)
    with col_c:
        st.subheader("Products per category")
        cat = q(
            "SELECT category, COUNT(*) products FROM products "
            "GROUP BY category ORDER BY products DESC"
        ).set_index("category")
        st.bar_chart(cat)
    with col_d:
        st.subheader("Top return reasons")
        ret = q(
            "SELECT reason, COUNT(*) times FROM returns "
            "GROUP BY reason ORDER BY times DESC"
        ).set_index("reason")
        st.bar_chart(ret)

# --------------------------- SCHEMA TAB -----------------------------------
with tab_schema:
    st.header("Database schema")

    st.subheader("Tables & columns")
    for table, cols in SCHEMA.items():
        st.markdown(f"**{table}** — {', '.join(cols)}")

    st.subheader("Relationships")
    for a, b in RELATIONSHIPS:
        st.markdown(f"- `{a}` → `{b}`")

    st.subheader("Glossary")
    for term, meaning in GLOSSARY.items():
        st.markdown(f"- **{term}**: {meaning}")

    st.subheader("Reference values")
    st.markdown(f"**Cities:** {', '.join(CITIES)}")
    st.markdown(f"**Categories:** {', '.join(CATEGORIES)}")

    st.subheader("Sample data")
    for table in SCHEMA:
        with st.expander(f"Preview: {table}"):
            st.dataframe(
                run_sql(f"SELECT * FROM {table} LIMIT 5", DB_PATH).dataframe,
                use_container_width=True,
            )

# ------------------------ DELIVERABLES TAB --------------------------------
with tab_deliv:
    st.header("What to submit")
    st.markdown(
        """
**Deliverable 1 — One-page plan**
- Five-question mapping table (question → Phase A SQL → Phase B SQL → Phase C check)
- A prediction for how each phase performs
- One sentence on what you trust in production
- Template: `docs/PLAN_TEMPLATE.md`

**Deliverable 2 — Notebook**
- All three phases with `PREDICT → RUN → RECORD` comments
- A hallucination demo (model invents a column/table)
- A blocked dangerous query (e.g. `DROP TABLE`)
- File: `notebooks/TalkToData_notebook_starter.ipynb`

**Deliverable 3 — Streamlit UI (this app)**
- Non-technical user types a question
- Sees the answer **plus** the generated SQL **plus** a human approval gate

**Deliverable 4 — CEO trust memo**
- Half a page arguing for human SQL review
- Include one wrong-but-valid SQL example
- Template: `docs/TRUST_MEMO_TEMPLATE.md`

---
**Final recommendation:** Phase C — Hugging Face generation + rule-based
guardrails + human approval. Valid-looking SQL can still be wrong, so the SQL
verification view is the trust mechanism, not decoration.
        """
    )
    st.subheader("The five questions")
    st.dataframe(
        pd.DataFrame(
            [{"key": x.key, "question": x.text, "gold_sql": x.gold_sql} for x in FIVE_QUESTIONS]
        ),
        use_container_width=True,
    )
