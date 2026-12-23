# PharmAgent

## Run
    ollama pull llama3.2
    cd frontend && npm install && npm run build && cd ..
    pip install -r requirements.txt pytest
    python -m pytest
    python -m uvicorn backend.app:app --reload
Open http://127.0.0.1:8000. Get the data first: python scripts/get_data.py, then delete pharm.db. Price, stock and expiry are made-up demo values.

## Settings (environment variables)
- OLLAMA_MODEL, OLLAMA_URL
- ADMIN_KEY (default demo-admin, change it)
- WEBHOOK_URL: n8n or Zapier webhook for order and review events
- LANGSMITH_TRACING=true, LANGSMITH_API_KEY: traces go to LangSmith's cloud, including chat text and medical history. Use mock data only.

## Flow
Text or voice -> Pharmacist agent (Ollama extracts) -> Compliance agent (rules decide) -> order or pharmacist queue -> execution (stock, webhook) and refill alerts.

## Before real use
- Safety rules in backend/engine.py cover 5 ingredients and are not clinically verified.
- No customer login. Stock starts at 50. Refill model is trained on synthetic data.
- Voice uses the browser's speech service, which may send audio off the device.
