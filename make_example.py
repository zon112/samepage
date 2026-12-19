"""Builds example.json from five versions written by hand. Replace it with a saved live run when there is one."""
import json, subprocess, sys, time
import core

RULE = "Orders over $50 ship free, otherwise shipping is $5. Members get 10% off."
T = """def price(total, member):
    items = total * 0.9 if member else total
    shipping = 0 if {test} else 5
    return {end}"""
V = [("code", "Your code", "The code being checked", "", "items > 50", "items + shipping"),
     ("A", "Reading A", "Free shipping depends on the order total before the member discount.", "Orders over $50", "total > 50", "items + shipping"),
     ("B", "Reading B", "An order of exactly $50 also ships free.", "over $50", "total >= 50", "items + shipping"),
     ("C", "Reading C", "Free shipping depends on the discounted total, and exactly $50 counts.", "Orders over $50 ship free", "items >= 50", "items + shipping"),
     ("D", "Reading D", "The 10% member discount covers shipping as well.", "Members get 10% off", "total > 50", "items + shipping * (0.9 if member else 1)")]
orders, versions = core.build_orders(RULE), []
for id_, label, meaning, quote, test, end in V:
    code = T.format(test=test, end=end)
    assert core.check_code(code) is None and (id_ == "code" or core.quote_in_rule(quote, RULE))
    t = time.perf_counter()
    out = subprocess.run([sys.executable, "-I", "-c", core.build_script(code, orders, "M:")], capture_output=True, text=True, check=True).stdout
    versions.append(dict(id=id_, label=label, by="written by hand", meaning=meaning, quote=quote, code=code,
                         results=core.parse_output(out, "M:", len(orders)), sandbox="", ms=round((time.perf_counter() - t) * 1000)))
rep = core.make_report(RULE, orders, versions)
q = {i["index"] for i in rep["questions"]}
R = {v["id"]: v["results"] for v in versions}
rep.update(source="hand", ranAt="", problems=[], people=[
    {"name": "You", "answers": [R["A"][i["index"]] for i in rep["questions"]]},
    {"name": "Sam", "answers": [R["C"][i["index"]] for i in rep["questions"]]}], match="A",
    wrong=[orders[i] for i in range(len(orders)) if R["A"][i] != R["code"][i]])
json.dump(rep, open("example.json", "w"))
print(len(orders), "orders,", rep["differ"], "differ; wrong:", rep["wrong"])
for i, x in enumerate(rep["questions"]): print(x, [p["answers"][i] for p in rep["people"]], R["code"][x["index"]])
