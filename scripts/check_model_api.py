"""Check only the configured model API; never print credentials or error bodies."""
import json
import os
import re
import sys
import urllib.error
import urllib.request

base = os.environ.get("OPENAI_API_BASE", "").rstrip("/")
key = os.environ.get("OPENAI_API_KEY", "")
model = os.environ.get("LLM_MODEL") or "GPT-6.1-Sol"
if not base.startswith("https://") or not key:
    sys.exit("Missing OPENAI_API_KEY or HTTPS OPENAI_API_BASE secret.")
if not re.fullmatch(r"[A-Za-z0-9._:/-]+", model):
    sys.exit("Invalid model identifier.")

def request(path, payload=None):
    req = urllib.request.Request(
        base + path,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "zotero-arxiv-daily-api-check"},
    )
    # Keep the configured destination: do not forward credentials to redirects.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    opener = urllib.request.build_opener(NoRedirect)
    with opener.open(req, timeout=75) as response:
        return json.load(response)

try:
    catalog = request("/models")
    for item in catalog.get("data", []):
        if str(item.get("id", "")).lower() == model.lower():
            model = item["id"]
            break
except (urllib.error.HTTPError, urllib.error.URLError, ValueError, TimeoutError):
    print("Model catalog unavailable; using the requested model identifier.")

probes = [
    ("response", "/responses", {"model": model, "input": "Reply exactly OK.", "max_output_tokens": 256, "stream": False}),
    ("chat_completion", "/chat/completions", {"model": model, "messages": [{"role": "user", "content": "Reply exactly OK."}], "max_tokens": 256, "stream": False}),
]
for mode, path, payload in probes:
    try:
        result = request(path, payload)
        valid = result.get("object") == "response" if mode == "response" else bool(result.get("choices"))
        if not valid:
            print(f"{mode}: unexpected response structure.")
            continue
        print(f"API_CHECK_MODEL={model}")
        print(f"API_CHECK_MODE={mode}")
        print("API_CHECK_OK=true")
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as f:
                f.write(f"Model API verified. Model: `{model}`. Protocol: `{mode}`.\n")
        break
    except urllib.error.HTTPError as exc:
        print(f"{mode}: HTTP {exc.code} (error body omitted).")
        if exc.code in (401, 403, 429):
            sys.exit("Check API key, model permission, quota, or rate limit.")
    except (urllib.error.URLError, ValueError, TimeoutError):
        print(f"{mode}: network timeout, connection failure, or invalid JSON.")
else:
    sys.exit("Neither API probe succeeded. Credentials have not been printed.")
