import asyncio, json, time
from collections import deque
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import BaseModel
import core, os, services

HERE = Path(__file__).parent
app = FastAPI(title="SamePage")
env = Environment(loader=FileSystemLoader(HERE / "templates"), autoescape=select_autoescape())
env.filters["money"] = lambda v: "Crashes" if v == "error" else f"${v:,.2f}"
DEMOS = json.loads((HERE / "demos.json").read_text(encoding="utf-8"))
recent = deque()
BUILD = 21
NOSANA = services.nice_name(services.NOSANA_MODEL) + " on Nosana"


def too_busy(limit=20, window=600):
    """Protects the API credits. Counted per server instance."""
    now = time.time()
    while recent and now - recent[0] > window:
        recent.popleft()
    if len(recent) >= limit:
        return True
    recent.append(now)
    return False


class RunRequest(BaseModel):
    rule: str
    code: str = ""


def summary(d):
    """Plain numbers for the evidence table, worked out from the saved results."""
    runs = [v["results"] for v in d["versions"]]
    gaps = [max(r[i] for r in runs) - min(r[i] for r in runs) for i in range(len(d["orders"])) if "error" not in {r[i] for r in runs}]
    return {"gap": max(gaps, default=0), "ms": max(v["ms"] for v in d["versions"])}


@app.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
def home(request: Request):
    data = json.dumps(DEMOS).replace("<", "\\u003c")
    rows = [{**d, **summary(d)} for d in DEMOS]
    return env.get_template("index.html").render(demos=rows, data=data, qwen_on=services.qwen_on(), nosana=NOSANA, site=f"https://{request.url.netloc}",
                                                 live=all(d["source"] == "live" for d in DEMOS))


@app.get("/api/health")
async def health():
    keys = ("DAYTONA_API_KEY", "QWEN_API_KEY", "NOSANA_API_KEY")
    return {**{k: bool(os.getenv(k, "").strip()) for k in keys}, "build": BUILD,
            "second_model": await services.second_model(), "models": services.catalog["ids"]}


@app.post("/api/run")
async def run(req: RunRequest):
    rule, pasted = " ".join(req.rule.split()), req.code.strip()
    fail = lambda msg, status=400, **more: JSONResponse({"error": msg, **more}, status_code=status)
    if not 15 <= len(rule) <= 400:
        return fail("Write the rule in one to three sentences (15 to 400 characters).")
    if "$" not in rule:
        return fail("SamePage checks pricing rules for now, so include at least one dollar amount.")
    if problem := core.cannot_check(rule):
        return fail(problem)
    if pasted and (problem := core.check_code(pasted)):
        return fail(problem)
    if too_busy():
        return fail("A lot of people are testing rules right now. Try again in a few minutes, or use the example.", 429)

    began = time.perf_counter()

    async def own_code():
        return pasted or await services.write_code(rule)

    first, first_name = (services.qwen, "Qwen Cloud") if services.qwen_on() else (services.nosana, NOSANA)
    code, q, n = await asyncio.gather(own_code(), services.find_readings(first, rule, 0),
                                      services.second_readings(rule), return_exceptions=True)
    problems = []
    if isinstance(code, Exception):
        return fail("The AI that writes your code didn't respond. Try again, or use the example.", 502, detail=[str(code)[:300]])
    versions = [{"id": "code", "label": "Your code", "by": "you" if pasted else first_name,
                 "meaning": "The code being checked", "quote": "", "code": code}]
    second = n if isinstance(n, tuple) else (NOSANA, n)
    for name, found in ((first_name, q), second):
        if isinstance(found, Exception):
            problems.append(f"{name}: {str(found)[:200]}")
            continue
        for f in found:
            letter = "ABCDEF"[len(versions) - 1]
            versions.append({"id": letter, "label": f"Reading {letter}", "by": name, "meaning": str(f["meaning"])[:240],
                             "quote": str(f["quote"])[:160], "code": str(f["code"])})
    if len(versions) == 1:
        return fail("Neither AI returned a usable reading. Try again, or use the example.", 502, detail=problems)
    orders = core.build_orders(rule)
    try:
        ran, more = await services.run_all(versions, orders)
    except Exception as e:
        return fail("The sandboxes didn't start. Try again, or use the example.", 502,
                    detail=[f"{type(e).__name__}: {str(e)[:200]}"])
    problems += more
    if not any(v["id"] == "code" for v in ran) or len(ran) < 2:
        return fail("The code couldn't be run in the sandboxes. Try again, or use the example.", 502, detail=problems)
    tried, sandbox_ms = len(ran), max(v["ms"] for v in ran)
    readings = [v for v in ran if v["id"] != "code"]
    prices = [[x for x in v["results"] if x != "error"] for v in readings]
    out = {v["id"]: "It gives a negative price" for v, p in zip(readings, prices) if p and min(p) < 0}
    out |= {v["id"]: "It counts the exact limit, but the rule says over" for v in readings if core.breaks_limit(v["meaning"], rule)}
    out = {**await services.review(rule, readings, orders, core.sample_orders(ran, orders, rule)), **out}
    if len(out) == len(readings):
        out = {}
    rejected = [{"meaning": v["meaning"], "reason": out[v["id"]]} for v in readings if v["id"] in out]
    ran = [v for v in ran if v["id"] not in out]
    ran = core.drop_repeats(ran)
    return {**core.make_report(rule, orders, ran), "tried": tried, "rejected": rejected, "sandboxMs": sandbox_ms, "seconds": round(time.perf_counter() - began, 1),
            "problems": problems, "source": "live",
            "ranAt": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}


class ClearerRequest(BaseModel):
    rule: str
    code: str
    examples: list[str] = []


@app.post("/api/clearer")
async def clearer(req: ClearerRequest):
    """Rewrite the rule as plain steps, then prove the new words work. The AI writes new code three times from the words
    alone, and Daytona runs each one beside the version the owner agreed with. If any price differs, rewrite it once more."""
    rule, code = " ".join(req.rule.split()), req.code.strip()
    examples = [" ".join(e.split())[:160] for e in req.examples[:4]]
    if not 15 <= len(rule) <= 400 or "$" not in rule or core.check_code(code):
        return JSONResponse({"error": "That rule couldn't be tested."}, status_code=400)
    if too_busy():
        return JSONResponse({"error": "A lot of people are testing rules right now. Try again in a few minutes."}, status_code=429)
    began, orders, best, again = time.perf_counter(), core.build_orders(rule), None, ""
    for attempt in (1, 2):
        try:
            steps = await services.rewrite(rule, code, again)
            words = steps + ("\n\nExamples:\n" + "\n".join("- " + e for e in examples) if examples else "")
            codes = await asyncio.gather(*(services.write_code(words, about=rule) for _ in range(3)), return_exceptions=True)
            tries = [{"id": f"try{n}", "label": f"Try {n}", "code": c} for n, c in enumerate(codes, 1) if isinstance(c, str)]
            ran, _ = await services.run_all([{"id": "code", "label": "Agreed version", "code": code}, *tries], orders)
        except Exception:
            continue
        agreed = next((v for v in ran if v["id"] == "code"), None)
        ran = [v for v in ran if v["id"] != "code"]
        if not agreed or not ran:
            continue
        wrong = [[i for i, (a, b) in enumerate(zip(v["results"], agreed["results"])) if a != b] for v in ran]
        if best is None or sum(map(len, wrong)) < sum(x["wrong"] for x in best["tries"]):
            best = {"steps": steps, "clearer": words, "attempt": attempt, "orders": len(orders),
                    "tries": [{"wrong": len(w), "code": v["code"], "sandbox": v["sandbox"], "ms": v["ms"]} for v, w in zip(ran, wrong)]}
        if not any(wrong):
            break
        bad, v = next((w, v) for w, v in zip(wrong, ran) if w)
        again = (f'\nYour last try was:\n{steps}\nSomeone who followed it charged {v["results"][bad[0]]} for an amount of {orders[bad[0]][0]}'
                 f'{" with member True" if orders[bad[0]][1] else ""}. The right price is {agreed["results"][bad[0]]}. Reword it so that can\'t happen.')
    if not best:
        return JSONResponse({"error": "The clearer rule couldn't be tested. Try again."}, status_code=502)
    return {**best, "seconds": round(time.perf_counter() - began, 1)}


@app.get("/api/qwen-demo")
async def qwen_demo():
    """Shows the Qwen Cloud path running with a stand-in, because we have no key. Every reply says it is simulated."""
    return await services.qwen_demo()


@app.post("/api/agent")
async def agent(req: RunRequest):
    """The same check in a short form that an AI agent can read and post in a chat room."""
    full = await run(req)
    if isinstance(full, JSONResponse):
        return full
    code = full["versions"][0]
    def describe(q):
        n, unit, group = q["total"], full["unit"], full["group"]
        person = "A customer" if not group else f"A {group}" if q["member"] else f"A customer who isn't a {group}"
        what = f"orders ${n} of items" if unit == "dollar" else f"stays {n:g} {unit}{'' if n == 1 else 's'}" if unit in ("hour", "day", "night") else f"buys {n} {unit}{'' if n == 1 else 's'}"
        return f"{person} {what}. What should they pay? " + " or ".join(f"${o:,.2f}" for o in q["options"]) + ", or something else?"
    asks = [f"{i}. {describe(q)}" for i, q in enumerate(full["questions"], 1)]
    post = "\n".join([f'I tested "{full["rule"]}" with {full["tried"]} versions on {len(full["orders"])} orders using SamePage.',
                      *(["The rule can mean different things. Please reply with your answers:"] + asks if asks else ["Every version charged the same, so I found no difference. That doesn't prove the rule is clear."])])
    return {"post_this_first": post, "rule": full["rule"], "orders_tested": len(full["orders"]), "orders_priced_differently": full["differ"],
            "amount_is": full["unit"], "customer_group": full["group"], "code_checked": code["code"],
            "questions": [{"amount": q["total"], "in_group": q["member"], "possible_prices": q["options"],
                           "code_charges": code["results"][q["index"]]} for q in full["questions"]],
            "readings": [{"meaning": v["meaning"], "prices": [v["results"][q["index"]] for q in full["questions"]],
                          "code": v["code"]} for v in full["versions"][1:]]}


@app.get("/agent.md", response_class=PlainTextResponse)
def agent_guide(request: Request):
    return (HERE / "agent.md").read_text(encoding="utf-8").replace("SITE", f"https://{request.url.netloc}")
