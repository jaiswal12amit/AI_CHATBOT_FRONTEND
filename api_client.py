"""The only place that knows about the backend."""
import os

import requests

API = os.getenv("API_URL", "http://localhost:8000").rstrip("/")


def call(method, path, **kwargs):
    try:
        r = requests.request(method, f"{API}{path}", timeout=600, **kwargs)
    except requests.RequestException:
        raise RuntimeError(f"Cannot reach the backend at {API}.")
    if not r.ok:
        try:
            detail = r.json()["detail"]
        except (ValueError, KeyError):
            detail = f"Server error {r.status_code}"
        raise RuntimeError(str(detail))
    return r.json() if r.content else None
