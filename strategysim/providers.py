"""Explicit opt-in adapters. Never read credentials from competition data."""
import http.client
import json
import os
import re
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


def aws_error(exc, operation=None):
    """Keep the AWS denial reason while removing common identity details."""
    response = getattr(exc, "response", {})
    error = response.get("Error", {})
    code = error.get("Code", type(exc).__name__)
    action = operation or getattr(exc, "operation_name", None) or "AWS session"
    detail = f"{action} failed ({code})"
    if code in ("AccessDenied", "AccessDeniedException", "UnauthorizedOperation"):
        message = " ".join(error.get("Message", "").split())
        message = re.sub(r"arn:[^: ]+:(?:iam|sts)::[^ ]+", "[identity]", message)
        message = re.sub(r"\b[0-9]{12}\b", "[account]", message)
        if message:
            detail += " " + message
    request = response.get("ResponseMetadata", {}).get("RequestId")
    if request:
        detail += f" (request {request})"
    return detail


def bedrock(model, *, session=None, on_usage=None, max_tokens=None, luna_schema=None):
    try:
        import boto3
        from botocore.config import Config
        from botocore.exceptions import BotoCoreError, ClientError
    except ImportError as exc:
        raise ValueError("Install strategysim[bedrock] to use Bedrock") from exc

    cap = 4096 if model.endswith(("claude-haiku-5-5", "gpt-5.6-luna")) else 2048
    if max_tokens is not None:
        if type(max_tokens) is not int or max_tokens < 1:
            raise ValueError("Expected a positive output token limit")
        cap = max_tokens
    config = Config(retries={"total_max_attempts": 1}, read_timeout=300 if cap > 4096 else 120)
    try:
        client = (session or boto3).client("bedrock-runtime", config=config)
    except (BotoCoreError, ClientError) as exc:
        raise ValueError(aws_error(exc, f"Create Bedrock client for {model}")) from exc

    options = {}
    if model == "eu.anthropic.claude-sonnet-4-6":
        # Sonnet 4.6 supports a separate thinking budget within maxTokens.
        # Leave space for the JSON decision even on smaller requests.
        if cap >= 2048:
            options["additionalModelRequestFields"] = {
                "thinking": {"type": "enabled", "budget_tokens": min(4096, cap//2)}
            }
    if luna_schema is not None:
        if not model.endswith("openai.gpt-5.6-luna"):
            raise ValueError("Luna output format requires Luna")
        operation = client.meta.service_model.operation_model("Converse")
        if "outputConfig" not in operation.input_shape.members:
            raise ValueError("Luna structured output requires newer boto3. Run python -m pip install -U boto3")
        schema = dict(name="quarterly_decision", schema=json.dumps(luna_schema, allow_nan=False))
        options = dict(outputConfig={"textFormat": {"type": "json_schema", "structure": {"jsonSchema": schema}}},
                       additionalModelRequestFields={"text": {"format": {"strict": True}}})

    def complete(prompt):
        try:
            result = client.converse(modelId=model, inferenceConfig={"maxTokens": cap},
                                     messages=[{"role": "user", "content": [{"text": prompt}]}], **options)
        except (BotoCoreError, ClientError) as exc:
            raise ValueError(aws_error(exc, f"Converse for {model}")) from exc
        if on_usage:
            on_usage(dict(result.get("usage", {}), maxTokens=cap, stopReason=result.get("stopReason")))
        if result.get("stopReason") == "max_tokens":
            used = result.get("usage", {}).get("outputTokens", "unknown")
            raise ValueError(f"Truncated decision from {model} (maxTokens={cap}, outputTokens={used}). "
                             "No partial decision accepted.")
        if luna_schema is not None and result.get("stopReason") != "end_turn":
            raise ValueError(f"Luna decision incomplete ({result.get('stopReason')})")
        return "".join(block["text"] for block in result["output"]["message"]["content"] if "text" in block)
    return complete


def completion(name, model):
    if name == "bedrock" and model.strip():
        return bedrock(model)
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
    return complete


def provider(name, model):
    return model_adapter(completion(name, model))
