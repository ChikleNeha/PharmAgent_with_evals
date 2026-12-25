# PharmAgent

A multi-agent pharmacy storefront and pharmacist console that takes text or voice requests and routes risky orders to a human.

![Status: WIP](https://img.shields.io/badge/status-work_in_progress-orange)

> **Status: Actively under development.** Evaluation metrics are used to catch failure modes and are not final production benchmarks.

## Key Features

- **Multi-agent orchestration:** a router hands requests to Pharmacist/Advisor, Compliance and Customer Support agents, with Refill and Execution steps in plain code. Customer Support replaced the original Tele-Pharmacist path.
- **Drug-interaction checks:** rules first, then a `llama3.2` tool-calling check at order time when the customer's history needs it.
- **Risk-based routing:** low-risk orders are processed instantly; high-risk orders and sensitive support requests go to the admin safety queue.
- **SQLite persistence** for medicines, customers, medical histories, orders, support tickets and chats.
- **Streaming chat** over Server-Sent Events, with visible processing steps.
- **LangSmith** tracing of agent calls and an evaluation baseline.

*Not medical advice. Safety rules are not clinically verified, and prices, stock, expiry dates and seeded customers are mock data.*

## Architecture & Agent Orchestration Workflow

### System architecture
![PharmAgent system architecture](docs/architecture.png)

The React storefront and admin console call a FastAPI backend. The agent layer uses a local Ollama model and reads and writes SQLite. LangSmith and the order webhook are optional external services.

### Agent orchestration
![PharmAgent agent orchestration](docs/orchestration.png)

1. Chat input passes an emergency-phrase check, then the **Router** labels it `chat`, `product`, `advice` or `support`.
2. **Pharmacist/Advisor** finds medicines and answers questions; **Support** retrieves the customer's orders from SQLite.
3. **Compliance** assesses results and orders. Low risk is approved and passed to **Execution**; high risk waits for the pharmacist.
4. **Refill** estimates the next refill from order history.

State is shared through SQLite (history, orders, tickets, chat messages), and results pass between agents as function arguments.

## Tech Stack

| Layer | Tools |
|---|---|
| Frontend | React 18, Vite 6, Tailwind CSS 3, Framer Motion, Recharts, lucide-react |
| Backend | Python, FastAPI, Uvicorn, SQLite |
| AI / ML | Ollama (`llama3.2`), scikit-learn |
| Data | Hugging Face `datasets` (`dmedhi/indian-medicines`), openpyxl |
| Observability | LangSmith |

## Project Structure

```text
.
├── backend/
│   ├── app.py          # API entry point
│   ├── agents.py       # LLM agents and tools
│   ├── engine.py       # safety rules and refill scoring
│   └── seed.py         # mock data
├── frontend/src/       # React app (entry: main.jsx)
├── scripts/get_data.py # dataset download
├── data/               # CSV files
├── docs/               # diagrams
├── tests/
├── eval_langsmith.py   # LangSmith evaluation
└── requirements.txt
```

## Getting Started (Run Locally)

**Prerequisites:** Python (developed on 3.12), Node.js (developed on 22), and [Ollama](https://ollama.com).

```bash
ollama pull llama3.2

python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

cd frontend && npm install && npm run build && cd ..

python scripts/get_data.py       # downloads the dataset to data/medicines.csv
python -m uvicorn backend.app:app --reload
```

Open http://127.0.0.1:8000. The default admin key is `demo-admin`.

The SQLite database (`pharm.db`) is created and seeded on first start. Delete it to reset.

For frontend development, keep the backend running and use `cd frontend && npm run dev`.

### Environment variables

The app reads variables from your shell; it does not load a `.env` file automatically.

```bash
export ADMIN_KEY="<choose-a-key>"
export LANGSMITH_TRACING=true
export LANGSMITH_API_KEY="<your-langsmith-key>"
export LANGSMITH_PROJECT="pharmagent"
# Optional
export LANGSMITH_ENDPOINT="<your-region-api-url>"   # non-US accounts
export WEBHOOK_URL="<your-n8n-or-zapier-url>"
export OLLAMA_URL="http://localhost:11434"
export DRUG_CSV="<path-to-another-csv>"
```

In PowerShell, use `$env:NAME="value"`. LangSmith traces include chat text and medical history, so use mock data only.

### Tests and evaluation

```bash
pip install pytest
python -m pytest
python eval_langsmith.py         # needs Ollama running and LANGSMITH_API_KEY
```

## Evaluation (Work in Progress : v3)

Tool-routing accuracy improved from **60% to 89%**, while the evaluation dataset grew from 10 to 18 cases, now including Hindi input.

| Metric | v1 (10 cases) | v3 (18 cases) |
|---|---|---|
| `tool_selection_accuracy` | 0.60 (6/10) | **0.89 (16/18)** |
| `non_empty_output` | 1.00 (10/10) | 0.94 (17/18) |
| Total tokens | not recorded | 3,915 (2,984 input / 931 output) |
| Cost | $0.00 | $0.00 |

*v1 and v3 use different dataset sizes, so the scores are not a like-for-like comparison.*

## Roadmap / Next Fixes

- [x] Wire token telemetry into LangSmith
- [x] Expand the evaluation dataset beyond 10 cases and re-run benchmarks
- [ ] Fix the 2 remaining routing misses
- [ ] Fix the 1 empty output
- [ ] Add sample screenshots or a short demo GIF/video

## License & Author

**License:** not yet specified.
**Author:** Neha ([NehaChikle on Hugging Face](https://huggingface.co/NehaChikle))