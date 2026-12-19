"""Qwen Cloud: writes the code from a pricing rule and finds the first three readings of it.

STATUS: complete, but not connected. We couldn't get a Qwen Cloud key during the event (account verification didn't go through).
- With QWEN_API_KEY set, every check on the site uses ask() below. Nothing else needs to change.
- Without a key, the site uses Nosana for these two jobs, and /api/qwen-demo runs this same code with a stand-in
  answering in place of Qwen Cloud. The stand-in's replies are saved answers, not live Qwen Cloud output.
"""
import asyncio, json, os
from pathlib import Path
import httpx

URL = os.getenv("QWEN_BASE_URL", "https://ap-southeast-1.maas.qwencloudapi.com/compatible-mode/v1")
MODEL = os.getenv("QWEN_MODEL", "qwen3.8-flash")


class QwenError(Exception):
    pass


def key():
    return os.getenv("QWEN_API_KEY", "").strip()


def connected():
    return bool(key())


def build_request(prompt):
    """The body we send to Qwen Cloud's OpenAI-compatible chat endpoint."""
    return {"model": MODEL, "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.6, "max_tokens": 3000, "enable_thinking": False}


async def ask(prompt, stand_in=None):
    """Send one prompt and return the reply text. `stand_in` answers instead of the real service, for the demo and tests."""
    if not connected() and stand_in is None:
        raise QwenError("Qwen Cloud key is not set")
    token = "no-key-stand-in" if stand_in else key()
    transport = httpx.MockTransport(stand_in) if stand_in else None
    async with httpx.AsyncClient(timeout=90, transport=transport) as client:
        for attempt in (1, 2, 3):
            try:
                r = await client.post(URL + "/chat/completions", json=build_request(prompt), headers={"Authorization": f"Bearer {token}"})
            except httpx.HTTPError as e:
                if attempt == 3:
                    raise QwenError(f"Qwen Cloud could not be reached ({type(e).__name__})")
                continue
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                await asyncio.sleep(1.5 * attempt)
                continue
            if r.status_code != 200:
                raise QwenError(f"Qwen Cloud answered {r.status_code}: {r.text[:200].replace(token, '[key]')}")
            try:
                return r.json()["choices"][0]["message"].get("content") or ""
            except (ValueError, KeyError, IndexError):
                raise QwenError("Qwen Cloud sent an answer we couldn't read")


# ---- The stand-in: replies in Qwen Cloud's format with saved answers for the online shop rule ----
SHOP = json.loads((Path(__file__).parent / "demos.json").read_text(encoding="utf-8"))[0]


def stand_in(request):
    """Plays the part of Qwen Cloud. Gets the real request and returns a saved answer in the same format."""
    prompt = json.loads(request.content)["messages"][0]["content"]
    if "Return only the function" in prompt:
        content = "```python\n" + SHOP["versions"][0]["code"] + "\n```"
    else:
        content = json.dumps([{k: v[k] for k in ("quote", "meaning", "code")} for v in SHOP["versions"][1:4]])
    return httpx.Response(200, json={"id": "stand-in", "model": MODEL, "choices": [
        {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}]})
