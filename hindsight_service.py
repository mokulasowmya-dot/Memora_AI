"""
Hindsight integration adapter.
Uses the official Python SDK when installed. Configure the endpoint and API key
for the Hindsight deployment. If not configured, the UI clearly reports offline.
"""
import os, importlib
from functools import lru_cache

@lru_cache(maxsize=1)
def client():
    endpoint = os.getenv("HINDSIGHT_BASE_URL", "").strip()
    if not endpoint:
        return None
    try:
        mod = importlib.import_module("hindsight_client")
        Hindsight = getattr(mod, "Hindsight")
        kwargs = {"base_url": endpoint, "timeout": 30.0}
        key = os.getenv("HINDSIGHT_API_KEY", "").strip()
        if key: kwargs["api_key"] = key
        return Hindsight(**kwargs)
    except Exception:
        return None

class HindsightAdapter:
    @property
    def bank_id(self): return os.getenv("HINDSIGHT_BANK_ID", "memora-incidents")

    def status(self):
        c = client()
        return {"configured": bool(os.getenv("HINDSIGHT_BASE_URL")), "available": c is not None,
                "bank_id": self.bank_id,
                "message": "SDK initialized; make a Retain/Recall request to verify server access." if c else
                "Hindsight is offline. Configure HINDSIGHT_BASE_URL and install hindsight-client."}

    def retain(self, content, context="MEMORA AI incident knowledge", document_id=None):
        c = client()
        if c is None: return {"ok": False, "reason": "Hindsight not configured"}
        args = {"bank_id": self.bank_id, "content": content, "context": context}
        if document_id: args["document_id"] = document_id
        try:
            result = c.retain(**args)
            return {"ok": True, "result": str(result)}
        except Exception as e:
            return {"ok": False, "reason": str(e)}

    async def recall(self, query):
        c = client()
        if c is None: return {"ok": False, "results": [], "reason": "Hindsight not configured"}
        try:
            result = await c.arecall(bank_id=self.bank_id, query=query, budget="mid", max_tokens=3000, include_chunks=True)
            items = []
            for x in (getattr(result, "results", None) or []):
                items.append({"id": str(getattr(x, "id", "")), "text": str(getattr(x, "text", "")),
                              "type": str(getattr(x, "type", "memory")), "context": str(getattr(x, "context", "") or "")})
            return {"ok": True, "results": items}
        except Exception as e:
            return {"ok": False, "results": [], "reason": str(e)}

hindsight = HindsightAdapter()
