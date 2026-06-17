# TalkToData — One-Page Plan (Deliverable 1)

**Name:** ____________________   **Date:** ____________________

## Goal
Build an NL-to-SQL assistant for our e-commerce SQLite database that a
non-technical teammate can use safely. Show the journey from brittle rules to
a transformer, and prove why a human still approves the SQL.

## Five-Question Mapping Table

| # | Natural-language question | Phase A (rule) SQL | Phase B (HF model) SQL | Phase C check (guardrail + warning) |
|---|---------------------------|--------------------|------------------------|-------------------------------------|
| 1 | How many customers do we have? | `SELECT COUNT(*) FROM customers;` | _(generated)_ | Passes; single read-only query |
| 2 | List the top 5 most expensive products. | `SELECT name, price FROM products ORDER BY price DESC LIMIT 5;` | _(generated)_ | Warn if no ORDER BY / LIMIT |
| 3 | What is the total revenue from all orders? | `SELECT SUM(total_amount) FROM orders;` | _(generated)_ | Passes; aggregation only |
| 4 | How many repeat customers do we have? | `SELECT COUNT(*) FROM customers WHERE is_repeat = 1;` | _(generated)_ | Warn if `is_repeat` missing |
| 5 | What are the most common return reasons? | `SELECT reason, COUNT(*) FROM returns GROUP BY reason ORDER BY ...;` | _(generated)_ | Warn if `returns` table missing |

## Phase Predictions

- **Phase A (rules):** Will nail the questions we anticipated, but break on any
  rewording or new question. Zero hallucination, low coverage.
- **Phase B (HF transformer):** Handles varied phrasing and unseen questions,
  but can hallucinate columns/tables or produce valid-looking-but-wrong SQL.
- **Phase C (guardrails + human):** Highest trust. Blocks destructive SQL,
  flags intent mismatches, and routes the final SQL past a human before it runs.

## Production-Trust Sentence

> In production I trust **Phase C** — Hugging Face generation constrained by
> rule-based guardrails and a human approval gate — because valid-looking SQL
> can still be wrong, and the SQL review step is the actual trust mechanism.
