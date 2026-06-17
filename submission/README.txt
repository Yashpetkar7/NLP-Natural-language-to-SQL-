TalkToData — Submission Folder
==============================

This folder contains the deliverables in ready-to-submit, downloadable formats.

Deliverable 1 — Plan
  File: Deliverable_1_Plan.docx
  One-page plan with the five-question mapping table (Phase A vs Qwen vs the
  Phase C check), three phase predictions, and the one-sentence production-trust
  call. Open in Microsoft Word / Google Docs.

Deliverable 2 — Working Notebook
  File: Deliverable_2_Notebook.ipynb
  Already EXECUTED, so all outputs are visible. Shows all three phases running
  (Phase B used the live Qwen2.5-Coder-32B model), the rule brittleness demo
  (prints None on reworded questions), the hallucination demo, and a blocked
  dangerous query (DROP TABLE). Open in Jupyter or upload to Google Colab.
  To re-run in Colab: upload the repo's src/ folder, or pip install the project,
  then Run All.

Deliverable 3 — The UI  (already shown to you, lives in the repo root)
  File: ../app.py  (run with:  streamlit run app.py)
  Streamlit app where a non-technical user types a question and sees the answer
  PLUS the generated SQL PLUS a human approval gate. Add a screenshot or short
  screen recording of the running app to this folder for submission.

Deliverable 4 — CEO Trust Memo
  File: Deliverable_4_Trust_Memo.docx
  Half-page memo to the CEO: supervised vs unsupervised, a concrete
  wrong-but-valid example from testing (count that silently filtered to repeat
  customers -> 31 instead of 60), two question types to never auto-answer, and a
  reflection on how the meaning of "trust" changed.

Notes
  - To export the .docx files to PDF: open in Word -> File -> Save As -> PDF.
  - The five-question results in these documents are real, taken from running
    the project against the seeded database (60 customers, 200 orders, etc.).
