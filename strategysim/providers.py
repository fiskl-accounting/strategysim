"""Explicit opt-in adapters. Never read credentials from competition data."""
import http.client
import json
import os
from urllib.parse import quote

from .quarterly import model_adapter

KEYS = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY",
        "gemini": "GEMINI_API_KEY", "ollama": None}


def post(host, path, headers, body):
    conn = (http.client.HTTPConnection("127.0.0.1", 11434, timeout=120) if host == "local"
            else http.client.HTTPSConnection(host, timeout=120))
    try:
        conn.request("POST", path, json.dumps(body), {"Content-Type": "application/json", **headers})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"{host} returned HTTP {response.status}")
        return json.loads(response.read())
    finally:
        conn.close()


def provider(name, model):
    if name not in KEYS or not model.strip():
        raise ValueError("Expected provider:model")
    variable = KEYS[name]
    key = os.environ.get(variable) if variable else None
    if variable and not key:
        raise ValueError(f"Missing {variable}")

    def complete(prompt):
        messages = [{"role": "user", "content": prompt}]
        if name == "openai":
            data = post("api.openai.com", "/v1/chat/completions", {"Authorization": f"Bearer {key}"},
                        dict(model=model, messages=messages, max_completion_tokens=2048,
                             response_format={"type": "json_object"}))
            return data["choices"][0]["message"]["content"]
        if name == "anthropic":
            data = post("api.anthropic.com", "/v1/messages",
                        {"x-api-key": key, "anthropic-version": "2023-06-01"},
                        dict(model=model, messages=messages, max_tokens=2048))
            return "".join(b["text"] for b in data["content"] if b["type"] == "text")
        if name == "gemini":
            path = "/v1beta/models/" + quote(model, safe="") + ":generateContent"
            data = post("generativelanguage.googleapis.com", path, {"x-goog-api-key": key},
                        dict(contents=[{"parts": [{"text": prompt}]}],
                             generationConfig=dict(responseMimeType="application/json", maxOutputTokens=2048)))
            return "".join(p["text"] for p in data["candidates"][0]["content"]["parts"]
                           if "text" in p and not p.get("thought"))
        data = post("local", "/api/chat", {}, dict(model=model, messages=messages, stream=False,
                                                  format="json", options={"num_predict": 2048}))
        return data["message"]["content"]
    def tournament_prompt(prompt):
        return complete("Tournament score awards 25 points for survival and up to 25 each "
                        "for cumulative profit, relative MRR growth and final subscriber share "
                        "by fraction of rivals beaten. Ties earn half credit. " + prompt)
    return model_adapter(tournament_prompt)
