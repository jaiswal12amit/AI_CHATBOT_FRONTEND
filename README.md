# DocuMind frontend
Streamlit client. It talks to the backend only over HTTP.

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    streamlit run app.py
Backend elsewhere? Set the API_URL environment variable (the .env file is not loaded automatically).
