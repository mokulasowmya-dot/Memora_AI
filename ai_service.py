import os, httpx

async def answer(message, context=""):
    base = os.getenv("LLM_BASE_URL", "").rstrip("/")
    key, model = os.getenv("LLM_API_KEY", ""), os.getenv("LLM_MODEL", "")
    if not (base and key and model):
        return {"mode":"demo","answer":
        "I can help investigate this incident. At the moment, the language model is not connected. "
        "Check the affected service, exact error message, timestamps, scope and recent changes. "
        "MEMORA's stored incidents and recalled Hindsight memories are shown as evidence when available. "
        "Treat possible causes as hypotheses until your IT team verifies them."}
    url = base if base.endswith("/chat/completions") else base + "/chat/completions"
    system = ("You are MEMORA AI, a helpful conversational IT incident assistant. Respond naturally and clearly, "
              "like a high-quality ChatGPT assistant. Use markdown headings and numbered steps where useful. "
              "Use provided incident and Hindsight context. Distinguish facts, recalled memories and hypotheses. "
              "Never claim an unverified fix is verified. Never ask for passwords, tokens or API keys.")
    try:
        async with httpx.AsyncClient(timeout=60) as http:
            r = await http.post(url, headers={"Authorization":f"Bearer {key}"},
                json={"model":model,"messages":[{"role":"system","content":system},
                      {"role":"user","content":f"MEMORA CONTEXT:\n{context}\n\nUSER:\n{message}"}],
                      "temperature":0.35})
            r.raise_for_status()
            payload = r.json()
            choices = payload.get("choices") or []
            if not choices:
                raise ValueError("LLM returned no choices")
            return {"mode":"live","answer":choices[0]["message"]["content"]}
    except Exception as exc:
        return {"mode":"error","answer":
        "The AI provider could not complete this request. "
        f"Provider error: {str(exc)}. "
        "MEMORA can still search stored incidents and Hindsight memories."}
