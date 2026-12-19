"""SamePage core: pure functions, no network. Every version of a rule defines price(total, member)."""
import ast, json, re
from collections import Counter

MAX_QUESTIONS = 4
GROUPS = {"student": r"students?", "senior": r"seniors?", "subscriber": r"subscribers?", "resident": r"residents?",
          "child": r"child(?:ren)?|kids?", "VIP": r"vips?", "staff member": r"staff|employees?", "teacher": r"teachers?",
          "new customer": r"(?:new|first[- ]time) (?:customers?|buyers?|shoppers?)", "member": r"members?|membership|loyalty"}
NOUN = r"(ticket|item|coffee|drink|book|shirt|pizza|bottle|class)(?:e?s)?"


def find_group(rule):
    """The kind of customer the rule treats differently, or None."""
    return next((g for g, words in GROUPS.items() if re.search(rf"\b(?:{words})\b", rule, re.I)), None)


def cannot_check(rule):
    """A plain message if the rule needs something we don't test yet, so nobody gets a question that makes no sense."""
    if re.search(r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)days?\b|\bweek(?:end|day)s?\b|\b\d{1,2}(?::\d\d)? ?[ap]m\b", rule, re.I):
        return "This rule depends on the day or the time of day, which SamePage can't check yet. Take that part out and try again."
    one = re.sub(r"\b(vip|student|senior|staff|resident|loyalty|new) members?\b", r"\1", rule, flags=re.I)
    named = [g for g, words in GROUPS.items() if re.search(rf"\b(?:{words})\b", one, re.I)]
    if len(named) > 1:
        return f"This rule names more than one type of customer ({' and '.join(named)}). SamePage checks one at a time, so leave one in and try again."
    return None


def find_unit(rule):
    """What the rule charges for: time, a counted thing such as "ticket", or "dollar" for an order total."""
    time = re.search(r"\b(?:per|first|each|every|an|extra|additional) (hour|day|night)s?\b|\b(hour)ly\b|/ ?(hour|day|night)\b|\$\d+ for \d+ (hour|day|night)s\b", rule, re.I)
    if time:
        return next(t for t in time.groups() if t).lower()
    thing = re.search(rf"\b(?:buy (?:\d+|one|two|three)|per) {NOUN}\b|\b{NOUN} (?:(?:are|is|cost|costs) )?\$[\d.]+", rule, re.I)
    if thing:
        return next(t for t in thing.groups() if t).lower()
    return "dollar"


def build_orders(rule):
    """100 order totals, dense around the $ amounts in the rule. Each is tried with and without the customer group.
    Rules about time use quarter hours up to 12, and rules about things use 1 to 50 of them."""
    groups, unit = ((False, True) if find_group(rule) else (False,)), find_unit(rule)
    if unit != "dollar":
        amounts = [q / 4 for q in range(1, 49)] if unit == "hour" else range(1, 51)
        return [[a, m] for a in amounts for m in groups]
    nums = [int(float(n.replace(",", ""))) for n in re.findall(r"\$\s?(\d[\d,]*(?:\.\d+)?)", rule)]
    nums = [n for n in nums if 0 < n <= 100000]
    top = max(nums, default=50)
    high = max(100, top * 2)
    totals = set()
    for n in nums:
        totals |= {v for v in (n - 1, n, n + 1) if v >= 1}
        totals |= {max(1, round(n * f)) for f in (1.02, 1.05, 1.08, 1.11, 1.18, 1.25)}
    totals = set(sorted(totals)[:60])
    i = 0
    grid = [1 + round(k * (high - 1) / 399) for k in range(400)]
    order = [k for step in (8, 4, 2, 1) for k in range(0, 400, step)]
    while len(totals) < 100 and i < len(order):
        totals.add(max(1, grid[order[i]]))
        i += 1
    return [[t, m] for t in sorted(totals) for m in groups]


def check_code(source):
    """Returns an error message, or None if the source defines price(total, member)."""
    if len(source) > 4000:
        return "The code is too long. Keep it under 4,000 characters."
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return "That isn't valid Python."
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "price" and len(node.args.args) == 2:
            return None
    return "The code needs a function called price(amount, member)."


def build_script(source, orders, marker):
    return source + f"""

import json as _json, math as _math
_out = []
for _t, _m in _json.loads({json.dumps(json.dumps(orders))}):
    try:
        _v = float(price(_t, _m))
        _out.append(round(_v + 1e-9, 2) if _math.isfinite(_v) else "error")
    except Exception:
        _out.append("error")
print({marker!r} + _json.dumps(_out))
"""


def parse_output(text, marker, count):
    for line in reversed((text or "").splitlines()):
        if line.startswith(marker):
            out = json.loads(line[len(marker):])
            if len(out) == count:
                return out
    raise ValueError("the version did not finish")


def quote_in_rule(quote, rule):
    norm = lambda s: re.sub(r"\s+", " ", re.sub(r"[\"'“”‘’]", "", s)).strip(" .,").lower()
    return bool(norm(quote)) and norm(quote) in norm(rule)


def json_list(text):
    """Cut the JSON list out of a model reply."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end <= start:
        raise ValueError("no JSON list in the reply")
    return text[start:end + 1]


def sample_orders(versions, orders, rule):
    """A few orders that show how the versions differ, plus some ordinary ones."""
    picks = set(pick_questions({v["id"]: v["results"] for v in versions}, orders, rule))
    plain, group = ([i for i, o in enumerate(orders) if o[1] is m] for m in (False, True))
    start = plain[:4] if find_unit(rule) != "dollar" else []
    return sorted(picks | set(start) | {part[len(part) * k // 5] for part in (plain, group) if part for k in range(1, 5)})


ROUNDING = r"\b(?:part|partial|portion|fraction|round(?:ed|s|ing)?|started|pro[- ]?rata|proportional(?:ly)?)\b"


def hint(rule):
    """What to look hardest at for this kind of rule, or None for the usual points."""
    unit = find_unit(rule)
    if unit == "hour" and not re.search(ROUNDING, rule, re.I):
        return "whether any started hour is charged as a full hour or only for the part used (one version must do each), and whether a cap or free time applies before or after a discount"
    if unit not in ("hour", "day", "night", "dollar"):
        return "whether an amount off comes off once or off every item, whether an offer repeats, and whether a percentage discount is taken before or after it"
    return None


def rounds_time(meaning, rule):
    """True if the reading charges part of an hour as a full one, and the rule doesn't say whether to."""
    return find_unit(rule) == "hour" and bool(re.search(ROUNDING, meaning, re.I)) and not re.search(ROUNDING, rule, re.I)


def breaks_limit(meaning, rule):
    """True if the rule says "over $50" but the reading counts exactly $50 as well."""
    return any(re.search(rf"\$\s?{re.escape(n)}(?![\d.]*\d) or (?:more|above|over)\b|\bat least \$\s?{re.escape(n)}(?![\d.]*\d)", meaning, re.I)
               for n in re.findall(r"\b(?:over|above|more than) \$\s?([\d,]+(?:\.\d+)?)", rule, re.I)
               if not re.search(rf"(?:\$\s?{re.escape(n)} or more|(?:at least|spend|from|to) \$\s?{re.escape(n)})\b", rule, re.I))


def add_math(code):
    """AI code often uses math.ceil without importing it."""
    code = str(code)
    return "import math\n\n" + code if re.search(r"\bmath\.", code) and not re.search(r"^\s*(?:import|from) math\b", code, re.M) else code


def parse_readings(text):
    """Pull the JSON list out of a model reply."""
    data = json.loads(json_list(text), strict=False)
    return [{**d, "code": add_math(d["code"])} for d in data if isinstance(d, dict) and d.get("code") and d.get("meaning")]


def parse_function(text):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    block = re.search(r"```(?:python)?\s*\n(.*?)```", text, flags=re.S)
    return add_math((block.group(1) if block else text).strip())


def drop_repeats(versions):
    """Keep your code, plus one reading for each distinct set of prices."""
    kept, seen = [], set()
    for v in versions:
        prices = json.dumps(v["results"])
        if v["id"] == "code":
            kept.append(v)
        elif prices not in seen:
            seen.add(prices)
            kept.append({**v, "label": f"Reading {'ABCDEF'[len(seen) - 1]}"})
    return kept


def differing(results):
    rows = list(results.values())
    return [i for i in range(len(rows[0])) if len({str(r[i]) for r in rows}) > 1] if rows else []


def pick_questions(results, orders, rule=""):
    """A small set of orders whose answers tell every distinct version apart (greedy)."""
    nums = [float(n.replace(",", "")) for n in re.findall(r"\$\s?(\d[\d,]*(?:\.\d+)?)", rule)]
    unit = find_unit(rule)
    edge = {"dollar": max(nums, default=50), "hour": 1.5}.get(unit, 3)
    names, pool, chosen = list(results), differing(results), []
    key = lambda n, qs: tuple(str(results[n][q]) for q in qs)
    while len(chosen) < MAX_QUESTIONS:
        now = len({key(n, chosen) for n in names})
        left = [i for i in pool if i not in chosen]
        if not left:
            break
        def score(i):
            c = Counter(key(n, chosen + [i]) for n in names)
            return (-len(c), max(c.values()), abs(orders[i][0] - edge))
        best = min(left, key=score)
        if len({key(n, chosen + [best]) for n in names}) == now:
            break
        chosen.append(best)
    return chosen


def make_report(rule, orders, versions):
    """versions: [{id, label, by, meaning, quote, code, results, sandbox, ms}]"""
    results = {v["id"]: v["results"] for v in versions}
    questions = []
    for q in pick_questions(results, orders, rule):
        seen = {str(r[q]): r[q] for r in results.values() if r[q] != "error"}
        questions.append({"index": q, "total": orders[q][0], "member": orders[q][1],
                          "options": sorted(seen.values())})
    return {"rule": rule, "group": find_group(rule), "unit": find_unit(rule), "orders": orders, "versions": versions, "questions": questions,
            "differ": len(differing(results))}
