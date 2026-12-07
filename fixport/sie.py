"""Minimal SIE Serverless REST client (no SDK; same wire contract).

Contracts from superlinked.com/docs/reference/api.md (Dec 7 2026):
- POST /v1/encode/<model>  {items:[{text}], params:{output_types:["dense"]}}
    -> {items:[{dense:{dims,dtype,values}}], usage}
- POST /v1/score/<model>   {query:{text}, items:[{id,text}]}
    -> {scores:[{item_id,score,rank}]}
- POST /v1/extract/<model> {items:[{text}], params:{labels|output_schema|instruction}}
    -> {items:[{entities,classifications,data,error}]}
- POST /v1/generate/<model> {prompt, max_new_tokens, temperature}
    -> {text, usage}
Model path IDs use double underscores: Qwen__Qwen3.5-4B
"""
import json, time, urllib.request, urllib.error

BASE = "https://api.superlinked.com"


def load_key(path="/home/sandbox/.vault/sie-api-key/password"):
    import os
    if os.environ.get("SIE_KEY"):
        return os.environ["SIE_KEY"].strip()
    with open(path) as f:
        return f.read().strip()


class SIE:
    def __init__(self, key=None):
        self.key = key or load_key()
        self.calls = 0
        self.credits = 0.0

    def _post(self, path, payload, retries=6):
        self.calls += 1
        body = json.dumps(payload).encode()
        req = urllib.request.Request(
            BASE + path, data=body,
            headers={"Authorization": "Bearer " + self.key,
                     "Content-Type": "application/json",
                     "Accept": "application/json"})
        for attempt in range(retries):
            try:
                with urllib.request.urlopen(req, timeout=180) as r:
                    out = json.loads(r.read().decode())
                    u = out.get("usage") or {}
                    self.credits += float(u.get("credits_charged_decimal", 0) or 0)
                    return out
            except urllib.error.HTTPError as e:
                txt = e.read().decode(errors="replace")[:300]
                if e.code in (429, 503):
                    wait = int(e.headers.get("Retry-After", "20"))
                    time.sleep(min(wait, 90))
                    continue
                raise RuntimeError("SIE %s %s: %s" % (e.code, path, txt))
            except Exception:
                if attempt == retries - 1:
                    raise
                time.sleep(5 * (attempt + 1))
        raise RuntimeError("SIE retries exhausted: " + path)

    def encode(self, model, texts):
        r = self._post("/v1/encode/" + model,
                       {"items": [{"text": t} for t in texts],
                        "params": {"output_types": ["dense"]}})
        return [it["dense"]["values"] for it in r["items"]]

    def score(self, model, query, docs, ids=None):
        ids = ids or ["doc-%d" % i for i in range(len(docs))]
        r = self._post("/v1/score/" + model,
                       {"query": {"text": query},
                        "items": [{"id": i, "text": d} for i, d in zip(ids, docs)]})
        return r["scores"]  # [{item_id, score, rank}] sorted desc

    def extract(self, model, texts, instruction=None, output_schema=None, labels=None):
        params = {}
        if instruction: params["instruction"] = instruction
        if output_schema: params["output_schema"] = output_schema
        if labels: params["labels"] = labels
        r = self._post("/v1/extract/" + model,
                       {"items": [{"id": "it-%d" % i, "text": t} for i, t in enumerate(texts)],
                        "params": params})
        return r["items"]

    def generate(self, model, prompt, max_new_tokens=1024, temperature=0.2):
        r = self._post("/v1/generate/" + model,
                       {"prompt": prompt, "max_new_tokens": max_new_tokens,
                        "temperature": temperature})
        return r["text"]

    def chat(self, model, prompt, max_tokens=2048, temperature=0.2):
        # model id with slashes, in the body (OpenAI-compatible route)
        r = self._post("/v1/chat/completions",
                       {"model": model.replace("__", "/"),
                        "messages": [{"role": "user", "content": prompt}],
                        "max_tokens": max_tokens, "temperature": temperature})
        return r["choices"][0]["message"]["content"]
