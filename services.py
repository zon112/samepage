"""The three sponsor services. Keys come from environment variables and are never logged."""
import asyncio, json, os, random, re, secrets, time
import httpx
import core, qwen_cloud

NOSANA_URL = os.getenv("NOSANA_BASE_URL", "https://inference.nosana.com/v1")
NOSANA_MODEL = os.getenv("NOSANA_MODEL", "qwen/qwen3.8-27b")

WRITE = """Write one Python function for this pricing rule:
"{rule}"

Signature: def price(amount, member)
- amount: {amount}
- member: {member}
- return: the full amount the customer pays, including any shipping
If the rule lists steps, follow them in that order. If it gives examples, the function must return exactly those prices.
Return only the function. No imports, no printing, no explanation."""

READ = """A shop wrote this pricing rule:
"{rule}"

Reasonable people may read it differently. Find the points where the words allow more than one reading, then write THREE versions. Each must follow a different reading and charge a different price on at least some orders.
Look hardest at this: {focus}

Rules:
- Each reading must fit the exact words. Copy the two to six words that allow it.
- Never contradict the plain words. "Over" and "above" leave out the exact amount, and so does "under".
- Do not add anything the rule does not mention.
- Each version is a Python function: def price(amount, member)
  amount is {amount}, member is {member}, and it returns the full amount paid including any shipping.
- Make the code do exactly what its sentence says, including at whole numbers.
- No imports and no printing.

Return only JSON, in this form:
[{{"quote": "two to six words copied from the rule", "meaning": "one short sentence, under 20 words, that a shop owner would understand", "code": "def price(amount, member):\\n    ..."}}]"""


REWRITE = """A shop wrote this pricing rule:
"{rule}"

People read it differently, so the owner chose the right prices. This Python function gives exactly those prices:
{code}

Here, amount is {amount} and member is {member}.

Rewrite the rule so nobody can misread it. Write two to five short numbered steps in plain words, in the order that gives these prices.
- Say which amount each limit and each discount uses: the original amount, or the amount after an earlier step.
- If the rule has a fee, say whether a discount covers it. Otherwise don't mention fees.
- Say what happens at exactly each limit.
- No code, no variable names and no examples. Under 90 words.
{again}
Return only the steps."""

REVIEW = """A shop wrote this pricing rule:
"{rule}"

Each reading below says how someone understood the rule, then shows the real prices their code gives.

{readings}

Find readings to throw out. Only use these reasons:
1. The prices don't match what the sentence says.
2. The reading contradicts the plain words of the rule. For example, "over $50" never includes exactly $50.
3. No sensible shop owner would mean it.
Keep readings that only differ in which step happens first, in whether a discount also covers a fee, in whether part of an hour counts as a full hour, in whether an amount off comes off once or off every item, or in how often an offer repeats, unless the rule settles it. "Not standard" or "not usual" is never a reason. If you are unsure, keep the reading.

Return only JSON. Use [] if every reading is fine:
[{{"id": "A", "reason": "under 12 words"}}]"""


class ServiceError(Exception):
    pass


FOCUS = ("whether part of an hour is charged in full, whether a limit is checked before or after a percentage discount, and which step happens first",
         "whether the percentage discount also covers fees, and whether an offer or a free amount repeats or is worked out on the original price")


def fill(prompt, rule, focus="", about=None):
    """about: the original rule, when `rule` is a longer, clearer version of it."""
    group = core.find_group(about or rule)
    unit = core.find_unit(about or rule)
    amount = {"dollar": "the order total in dollars before any discount",
              "hour": "the time in hours, which can be a fraction such as 1.25", "day": "how many days, a whole number",
              "night": "how many nights, a whole number"}.get(unit, f"how many {unit}s the customer buys, a whole number")
    return prompt.format(rule=rule, focus=focus, amount=amount, member=f"True if the customer is a {group}, otherwise False" if group else "always False here, so ignore it")


async def chat(name, url, key, model, prompt):
    if not key:
        raise ServiceError(f"{name} key is not set")
    base = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.6, "max_tokens": 3000}
    quick = {"chat_template_kwargs": {"enable_thinking": False}}
    async with httpx.AsyncClient(timeout=90) as client:
        body, tries = {**base, **quick}, 0
        while True:
            tries += 1
            try:
                r = await client.post(url + "/chat/completions", json=body, headers={"Authorization": f"Bearer {key}"})
            except httpx.HTTPError as e:
                if tries < 2:
                    continue
                raise ServiceError(f"{name} could not be reached ({type(e).__name__})")
            if r.status_code == 400 and body is not base:
                body = base
                continue
            if r.status_code in (429, 500, 502, 503, 504) and tries < 3:
                await asyncio.sleep(1.5 * tries)
                continue
            if r.status_code != 200:
                raise ServiceError(f"{name} answered {r.status_code}: {r.text[:200].replace(key, '[key]')}")
            try:
                return r.json()["choices"][0]["message"].get("content") or ""
            except (ValueError, KeyError, IndexError):
                raise ServiceError(f"{name} sent an answer we couldn't read")


# ---- Qwen Cloud: takes over writing code and finding readings when QWEN_API_KEY is set. See qwen_cloud.py ----
async def qwen(prompt, stand_in=None):
    try:
        return await qwen_cloud.ask(prompt, stand_in)
    except qwen_cloud.QwenError as e:
        raise ServiceError(str(e))


async def qwen_demo():
    """Run the Qwen Cloud steps with a stand-in answering in its place, so the path can be seen without a key."""
    rule = qwen_cloud.SHOP["rule"]
    ask = lambda prompt: qwen(prompt, qwen_cloud.stand_in)
    prompt = fill(WRITE, rule)
    code = core.parse_function(await ask(prompt))
    readings = await find_readings(ask, rule, 0)
    return {"simulated": True, "connected": qwen_cloud.connected(),
            "note": "We couldn't get a Qwen Cloud key during the event. This runs our real Qwen Cloud code, but a stand-in sends saved answers in its place.",
            "rule": rule, "request": {"method": "POST", "url": qwen_cloud.URL + "/chat/completions", "body": qwen_cloud.build_request(prompt)},
            "step_1_code": code, "code_problem": core.check_code(code), "step_2_readings": readings}


# ---- Nosana: hosts the model that writes code, finds readings and reviews them ----
def nosana(prompt, model=None):
    return chat("Nosana", NOSANA_URL, os.getenv("NOSANA_API_KEY", "").strip(), model or NOSANA_MODEL, prompt)


catalog = {"ids": None}


async def second_model():
    """A different model on Nosana to give a second opinion, or None if the key only offers one."""
    if os.getenv("NOSANA_MODEL_2"):
        return os.environ["NOSANA_MODEL_2"]
    if catalog["ids"] is None:
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                r = await client.get(NOSANA_URL + "/models", headers={"Authorization": f"Bearer {os.getenv('NOSANA_API_KEY', '').strip()}"})
            catalog["ids"] = [m["id"] for m in r.json()["data"]]
        except Exception:
            return None
    skip = re.compile(r"embed|rerank|whisper|flux|image|ocr|tts|audio|guard|diffusion|vl", re.I)
    others = [i for i in catalog["ids"] if i != NOSANA_MODEL and not skip.search(i)]
    for family in ("gpt-oss", "gemma", "deepseek", "glm", "mistral", "llama", "qwen"):
        for i in others:
            if family in i.lower():
                return i
    return None


def nice_name(model):
    short = model.split("/")[-1].replace(":", " ")
    return re.sub(r"^qwen", "Qwen", re.sub(r"(\d+)b\b", r"\1B", short))


async def second_readings(rule):
    """Ask the second model. If it is missing or fails, ask the first one again. Returns (who, readings)."""
    model = await second_model()
    if model:
        try:
            return nice_name(model) + " on Nosana", await find_readings(lambda p: nosana(p, model), rule, 1)
        except ServiceError:
            pass
    return nice_name(NOSANA_MODEL) + " on Nosana", await find_readings(nosana, rule, 1)


def qwen_on():
    return qwen_cloud.connected()


async def write_code(rule, about=None):
    ask, name = (qwen, "Qwen Cloud") if qwen_on() else (nosana, "Nosana")
    for _ in range(2):
        code = core.parse_function(await ask(fill(WRITE, rule, about=about)))
        if core.check_code(code) is None:
            return code
    raise ServiceError(f"{name} did not return a usable function")


async def rewrite(rule, code, again=""):
    """Turn the version the owner agreed with into plain steps that a person or an AI can follow."""
    prompt = fill(REWRITE.replace("{code}", "{{code}}").replace("{again}", "{{again}}"), rule)
    text = await nosana(prompt.replace("{code}", code).replace("{again}", again))
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).replace("**", "").strip()
    if not 20 <= len(text) <= 1200 or "def price" in text:
        raise ServiceError("the AI did not return a usable rule")
    return text


async def find_readings(ask, rule, focus):
    """Up to three readings from one model. Anything that misquotes the rule or isn't valid code is dropped."""
    for _ in range(2):
        try:
            found = core.parse_readings(await ask(fill(READ, rule, core.hint(rule) or FOCUS[focus])))
        except ValueError:
            continue
        good = [f for f in found if core.check_code(str(f["code"])) is None
                and core.quote_in_rule(str(f.get("quote", "")), rule)]
        if good:
            return good[:3]
    raise ServiceError("the model's readings failed our checks")


async def review(rule, versions, orders, picks):
    """A second look at each reading, using the prices that came back from the sandboxes. Returns {id: reason}."""
    unit, group = core.find_unit(rule), core.find_group(rule) or "member"
    say = lambda i: f"{'$%s order' % orders[i][0] if unit == 'dollar' else '%s %s(s)' % (orders[i][0], unit)}{', ' + group if orders[i][1] else ''}: ${versions_prices[i]:.2f}"
    blocks = []
    for v in versions:
        versions_prices = v["results"]
        blocks.append(f"{v['id']}. {v['meaning']}\n   " + "; ".join(say(i) for i in picks))
    ids = {v["id"] for v in versions if not core.rounds_time(v["meaning"], rule)}

    async def vote():
        try:
            found = json.loads(core.json_list(await nosana(REVIEW.format(rule=rule, readings="\n".join(blocks)))), strict=False)
            return {d["id"]: str(d.get("reason", ""))[:120] for d in found if isinstance(d, dict) and d.get("id") in ids}
        except (ServiceError, ValueError):
            return {}

    # Losing a fair reading is worse than asking one extra question, so both reviews must agree.
    one, two = await asyncio.gather(vote(), vote())
    return {i: reason for i, reason in one.items() if i in two}


# ---- Daytona: every version runs in its own offline sandbox ----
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


def is_full(error):
    """True if Daytona refused because the account already has as many sandboxes as it allows."""
    return bool(re.search(r"limit exceeded|too many requests|rate limit|\b429\b", str(error), re.I))


async def run_in_sandbox(d, source, orders):
    """One new sandbox with the internet blocked: run one version on every order, then delete it.
    If other checks are using every sandbox we're allowed, wait for a free one."""
    give_up = time.monotonic() + 75
    while True:
        try:
            return await run_once(d, source, orders)
        except Exception as e:
            if not is_full(e) or time.monotonic() > give_up:
                raise
            await asyncio.sleep(random.uniform(1, 3))


async def run_once(d, source, orders):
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
            platform["use"] = "v0"
            box, text = await run_original(d, script)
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
            why = "all our sandboxes were busy" if is_full(r) else f"{type(r).__name__}: {str(r)[:160]}"
            problems.append(f"{v['label']} didn't run ({why})")
        elif v["id"] != "code" and "error" in r["results"]:
            problems.append(f"{v['label']} crashed on some orders and was dropped")
        else:
            kept.append({**v, **r})
    return kept, problems
