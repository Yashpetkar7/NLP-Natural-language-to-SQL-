# Memo: Why a Human Must Review Generated SQL (Deliverable 4)

**To:** CEO
**From:** Data / NLP Team
**Re:** Keeping the human-in-the-loop in TalkToData

## The ask
Let TalkToData *generate* SQL automatically, but keep a one-click **human
approval step** before any query runs. It costs a few seconds; it prevents
confidently wrong answers from reaching decisions.

## Why generated SQL is risky even when it "works"
A language model produces SQL that is **syntactically valid and runs without
error**, yet answers a *different* question than the one we asked. There is no
exception, no red text — just a clean number that is quietly wrong. Dashboards
make wrong numbers look authoritative.

## A wrong-but-valid example
**Question:** "How many repeat customers do we have?"

**Model SQL (valid, runs fine):**
```sql
SELECT COUNT(*) AS repeat_customers FROM customers;
```

This returns **all 60 customers**, not the repeat ones. It forgot
`WHERE is_repeat = 1`. The query is valid SQL, executes instantly, and returns
a believable number — but it overstates loyal customers by ~2.5x. A human
reading the SQL (or heeding our "is_repeat missing" warning) catches it in
seconds; an auto-run pipeline ships the wrong figure into a board slide.

## Our safeguards (already built)
1. **Hard guardrails** block destructive/schema-changing SQL (`DROP`, `DELETE`,
   `UPDATE`, …) and unknown tables/columns. Only one read-only query can run.
2. **Intent warnings** flag likely mismatches (missing date filter, missing
   `is_repeat`, missing `returns` table, missing `ORDER BY`/`LIMIT`).
3. **Human approval gate** shows the SQL and requires an explicit "I reviewed
   and approve" before execution.

## Recommendation
Adopt **Phase C** as the production default. The SQL review screen is not
decoration — it is the trust mechanism that turns a plausible guess into an
accountable answer.
