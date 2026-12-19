"""The three sponsor services. Keys come from environment variables and are never logged."""
import asyncio, os, secrets, time
import httpx
import core

QWEN_URL = os.getenv("QWEN_BASE_URL", "https://ap-southeast-1.maas.qwencloudapi.com/compatible-mode/v1")
QWEN_MODEL = os.getenv("QWEN_MODEL", "qwen3.8-flash")
NOSANA_URL = os.getenv("NOSANA_BASE_URL", "https://inference.nosana.com/v1")
NOSANA_MODEL = os.getenv("NOSANA_MODEL", "qwen/qwen3.8-27b")

WRITE = """Write one Python function for this pricing rule:
"{rule}"

Signature: def price(total, member)
- total: the order amount in dollars before any discount
- member: {member}
- return: the full amount the customer pays, including any shipping
Return only the function. No imports, no printing, no explanation."""

READ = """A shop wrote this pricing rule:
"{rule}"

Reasonable people may read it differently. Find the points where the words allow more than one reading, then write THREE versions. Each must follow a different reading and charge a different price on at least some orders.
Look hardest at this: {focus}

Rules:
- Each reading must fit the exact words. Copy the two to six words that allow it.
- Do not add anything the rule does not mention.
- Each version is a Python function: def price(total, member)
  total is the order amount in dollars before any discount, member is {member}, and it returns the full amount paid including any shipping.
- No imports and no printing.

Return only JSON, in this form:
[{{"quote": "two to six words copied from the rule", "meaning": "one short sentence, under 20 words, that a shop owner would understand", "code": "def price(total, member):\\n    ..."}}]"""


class ServiceError(Exception):
    pass


FOCUS = ("whether a limit is checked before or after a percentage discount, and which step happens first",
         "whether an amount exactly on the limit counts, whether the percentage discount also covers fees, and whether an offer repeats or is worked out on the original price")


def fill(prompt, rule, focus=""):
    group = core.find_group(rule)
    return prompt.format(rule=rule, focus=focus, member=f"True if the customer is a {group}, otherwise False" if group else "always False here, so ignore it")


async def chat(name, url, key, model, prompt):
    if not key:
        raise ServiceError(f"{name} key is not set")
    base = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.6, "max_tokens": 3000}
    quick = {"enable_thinking": False} if name == "Qwen Cloud" else {"chat_template_kwargs": {"enable_thinking": False}}
    async with httpx.AsyncClient(timeout=90) as client:
        for body in ({**base, **quick}, base):
            try:
                r = await client.post(url + "/chat/completions", json=body, headers={"Authorization": f"Bearer {key}"})
            except httpx.HTTPError as e:
                raise ServiceError(f"{name} could not be reached ({type(e).__name__})")
            if r.status_code == 400 and body is not base:
                continue
            if r.status_code != 200:
                detail = r.text[:200].replace(key, "[key]")
                raise ServiceError(f"{name} answered {r.status_code}: {detail}")
            return r.json()["choices"][0]["message"].get("content") or ""


def qwen(prompt):
    return chat("Qwen Cloud", QWEN_URL, os.getenv("QWEN_API_KEY", "").strip(), QWEN_MODEL, prompt)


def nosana(prompt):
    return chat("Nosana", NOSANA_URL, os.getenv("NOSANA_API_KEY", "").strip(), NOSANA_MODEL, prompt)


def qwen_on():
    return bool(os.getenv("QWEN_API_KEY", "").strip())


async def write_code(rule):
    ask, name = (qwen, "Qwen Cloud") if qwen_on() else (nosana, "Nosana")
    for _ in range(2):
        code = core.parse_function(await ask(fill(WRITE, rule)))
        if core.check_code(code) is None:
            return code
    raise ServiceError(f"{name} did not return a usable function")


async def find_readings(ask, rule, focus):
    """Up to three readings from one model. Anything that misquotes the rule or isn't valid code is dropped."""
    for _ in range(2):
        try:
            found = core.parse_readings(await ask(fill(READ, rule, FOCUS[focus])))
        except ValueError:
            continue
        good = [f for f in found if core.check_code(str(f["code"])) is None
                and core.quote_in_rule(str(f.get("quote", "")), rule)]
        if good:
            return good[:3]
    raise ServiceError("the model's readings failed our checks")


def daytona_client():
    from daytona import AsyncDaytona, DaytonaConfig
    key = os.getenv("DAYTONA_API_KEY", "").strip()
    if not key:
        raise ServiceError("Daytona key is not set")
    return AsyncDaytona(DaytonaConfig(api_key=key))


async def run_current(d, script):
    """Daytona v2 (app.daytona.com keys)."""
    from daytona.v2 import NetworkPolicyInput
    box = await d.v2.create(network_policy=NetworkPolicyInput(block_all=True), wait_seconds=60)
    try:
        if box.state != "started":
            await box.wait()
        done = await box.exec(argv=["python3", "-c", script], execution_timeout=20)
        return str(box.id), done.output
    finally:
        try:
            await d.v2.delete(box)
        except Exception:
            pass


async def run_original(d, script):
    """Daytona v0 (app.daytona.io keys)."""
    from daytona.v0 import CreateSandboxFromSnapshotParams
    box = await d.v0.create(CreateSandboxFromSnapshotParams(language="python", network_block_all=True, ephemeral=True,
                                                            auto_stop_interval=5), timeout=60)
    try:
        done = await box.process.code_run(script, timeout=20)
        return str(box.id), done.result
    finally:
        try:
            await d.v0.delete(box)
        except Exception:
            pass


platform = {"use": None}


async def run_in_sandbox(d, source, orders):
    """One new sandbox with the internet blocked: run one version on every order, then delete it."""
    from daytona import DaytonaAuthenticationError
    marker = "R" + secrets.token_hex(8) + ":"
    script = core.build_script(source, orders, marker)
    began = time.perf_counter()
    if platform["use"] == "v0":
        box, text = await run_original(d, script)
    else:
        try:
            box, text = await run_current(d, script)
        except DaytonaAuthenticationError:
            box, text = await run_original(d, script)
            platform["use"] = "v0"
    return {"results": core.parse_output(text, marker, len(orders)), "sandbox": box,
            "ms": round((time.perf_counter() - began) * 1000)}


async def run_all(versions, orders):
    """Run every version in its own sandbox at the same time."""
    d = daytona_client()
    try:
        done = await asyncio.gather(*(run_in_sandbox(d, v["code"], orders) for v in versions), return_exceptions=True)
    finally:
        await d.close()
    kept, problems = [], []
    for v, r in zip(versions, done):
        if isinstance(r, Exception):
            problems.append(f"{v['label']}: {type(r).__name__}: {str(r)[:160]}")
        elif v["id"] != "code" and "error" in r["results"]:
            problems.append(f"{v['label']} crashed on some orders and was dropped")
        else:
            kept.append({**v, **r})
    return kept, problems
