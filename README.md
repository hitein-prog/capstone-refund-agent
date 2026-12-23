# capstone-refund-agent
# Customer Support & Refundability Risk AI Agent

A 100% local, open-weight customer support AI agent built with **Ollama (`gemma4:12b`)**, **ChromaDB (`nomic-embed-text`)**, and **scikit-learn**. The agent resolves customer support tickets by tracking live order statuses, retrieving company policy rules via Retrieval-Augmented Generation (RAG), and predicting refundability/abuse risk using a trained machine learning classifier.

## Project Architecture & Capabilities
1. **Order & Customer Lookup (`data/orders.csv`, `data/users.csv`):** Retrieves shipment tracking status, delivery dates, item categories, and customer return/chargeback history.
2. **Company Policy RAG (`data/company_policy.md`):** Embeds policy sections locally using `nomic-embed-text` in an in-memory ChromaDB vector store to answer return-window, delayed-shipment, and restricted-category questions.
3. **ML Refundability Risk Scoring (`src/risk_model.py`):** Uses a `RandomForestClassifier` trained on order amount, 60-day return frequency, account age, prior chargebacks, and restricted item categories to classify requests into `LOW`, `MEDIUM`, or `HIGH` risk tiers.
4. **Reproducible Text Logging (`reports/evaluation_report.md`):** Executes an automated test suite across four realistic support scenarios and writes full tool-call traces and agent responses into Markdown.

## Prerequisites
- **Python 3.10+**
- **Ollama** installed and running locally (`http://127.0.0.1:11434`)
- Local open-weight models pulled via Ollama:
  ```bash
  ollama pull gemma4:12b
  ollama pull nomic-embed-text
  ```

## How to Reproduce Results
1. Clone this repository and navigate to the project root:
   ```bash
   git clone git clone https://github.com/hitein-prog/capstone-refund-agent.git
   cd capstone-refund-agent
   ```
2. Create and activate a Python virtual environment:
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # macOS/Linux:
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Ensure Ollama is running in the background, then execute the agent evaluation script:
   ```bash
   python src/agent.py
   ```
5. Inspect the generated text logs and tool traces in `reports/evaluation_report.md`.

## Summary of Evaluation Findings
All detailed execution traces and model outputs are recorded in `reports/evaluation_report.md`:
- **TCK-01 (Package Tracking):** Accurately retrieved transit hub location (`In Transit - Patna Hub`) without falsely triggering refund workflows.
- **TCK-02 (High-Risk Refund Request):** Flagged `ORD-102` ($649.00 Opened Electronics, 4 past returns in 60 days, 1 prior chargeback) as `HIGH` refundability risk and enforced non-refundable opened-electronics policy rules.
- **TCK-03 (Delayed Shipment Policy):** Verified `ORD-103` exceeded the 7-business-day delay threshold (9 days in customs) and confirmed full refund/replacement eligibility.
- **TCK-04 (Expired Return Window):** Enforced the 30-day return cutoff (`35 days since delivery`) and final-sale clearance restriction for `ORD-104`.
