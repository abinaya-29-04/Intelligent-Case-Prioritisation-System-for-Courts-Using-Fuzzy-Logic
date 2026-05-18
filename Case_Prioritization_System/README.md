# Intelligent Case Prioritization (Fuzzy Logic) — Demo

This is a small demo web app that extracts simple features from case text files and ranks them by urgency using a fuzzy-logic rule set.

Quick start (Windows PowerShell):

1. Create a virtual environment and install dependencies

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

2. Run the app

```powershell
python main.py
```

3. Open http://127.0.0.1:5000 in your browser.
- Upload multiple case files using the upload form on the index page.
- Click "Process all uploaded cases and show dashboard" to see the prioritized dashboard.

Notes and limitations:
- Extraction is heuristic: `parser_module.py` uses simple keyword and regex heuristics to extract age, count adjournments, and detect sensitivity/public interest.
- The fuzzy rule base in `fuzzy_engine.py` is small and illustrative. You can extend rules and tune membership functions for production.
- Supported file types: `.txt` and `.docx` (add PDF support if needed).

Next steps (suggested):
- Improve NLP: use spaCy or transformers to extract structured facts like parties, dates, exact adjournment counts.
- Add an admin UI for adjusting fuzzy rules and membership parameters.
- Add unit tests and CI.
