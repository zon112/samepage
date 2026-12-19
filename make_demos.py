"""Builds demos-by-hand.json, a fallback for demos.json, from versions written by hand."""
import json, subprocess, sys
import core

F = "def price(total, member):\n"
DEMOS = [
 ("Online shop", "Orders over $50 ship free, otherwise shipping is $5. Members get 10% off.", [
  ("", "", "    items = total * 0.9 if member else total\n    return items + (0 if items > 50 else 5)"),
  ("Orders over $50", "Free shipping depends on the order total before the member discount.", "    items = total * 0.9 if member else total\n    return items + (0 if total > 50 else 5)"),
  ("over $50", "An order of exactly $50 also ships free.", "    items = total * 0.9 if member else total\n    return items + (0 if total >= 50 else 5)"),
  ("Members get 10% off", "The member discount covers shipping as well.", "    due = total + (0 if total > 50 else 5)\n    return due * 0.9 if member else due")]),
 ("Café", "Spend $20 and get $5 off. Students get 10% off.", [
  ("", "", "    due = total * 0.9 if member else total\n    return due - 5 if due >= 20 else due"),
  ("Spend $20", "The $20 is checked before the student discount, and the $5 comes off last.", "    due = total * 0.9 if member else total\n    return due - 5 if total >= 20 else due"),
  ("Students get 10% off", "The $5 comes off first, then students get 10% off what's left.", "    due = total - 5 if total >= 20 else total\n    return due * 0.9 if member else due"),
  ("Spend $20 and get $5 off", "The $5 comes off again for every $20 spent.", "    due = total * 0.9 if member else total\n    return due - 5 * (total // 20)")]),
 ("Food delivery", "Delivery is $6, or free for orders above $30. Subscribers get 15% off.", [
  ("", "", "    food = total * 0.85 if member else total\n    return food + (0 if food > 30 else 6)"),
  ("orders above $30", "Free delivery depends on the total before the subscriber discount.", "    food = total * 0.85 if member else total\n    return food + (0 if total > 30 else 6)"),
  ("Subscribers get 15% off", "The subscriber discount covers the delivery fee as well.", "    due = total + (0 if total > 30 else 6)\n    return due * 0.85 if member else due")]),
 ("Clothing sale", "Take $20 off orders over $100. Members get an extra 10% off.", [
  ("", "", "    due = total - 20 if total > 100 else total\n    return due * 0.9 if member else due"),
  ("an extra 10% off", "The 10% is worked out on the original price, not the reduced price.", "    due = total - 20 if total > 100 else total\n    return due - total * 0.1 if member else due"),
  ("orders over $100", "The $100 is checked after the member discount.", "    due = total * 0.9 if member else total\n    return due - 20 if due > 100 else due")]),
 ("Takeaway counter", "Orders under $15 pay a $2 small order fee. Seniors get 20% off.", [
  ("", "", "    due = total + 2 if total < 15 else total\n    return due * 0.8 if member else due"),
  ("Seniors get 20% off", "The senior discount covers the food only, not the fee.", "    food = total * 0.8 if member else total\n    return food + 2 if total < 15 else food"),
  ("Orders under $15", "The $15 is checked after the senior discount.", "    food = total * 0.8 if member else total\n    return food + 2 if food < 15 else food")])]
out = []
for title, rule, versions in DEMOS:
    orders, done = core.build_orders(rule), []
    for n, (quote, meaning, body) in enumerate(versions):
        code = F + body
        assert core.check_code(code) is None and (n == 0 or core.quote_in_rule(quote, rule)), (title, n)
        text = subprocess.run([sys.executable, "-I", "-c", core.build_script(code, orders, "M:")], capture_output=True, text=True, check=True).stdout
        done.append(dict(id="ABCD"[n - 1] if n else "code", label=f"Reading {'ABCD'[n - 1]}" if n else "Your code", by="written by hand",
                         meaning=meaning or "The code being checked", quote=quote, code=code, results=core.parse_output(text, "M:", len(orders)), sandbox="", ms=0))
    out.append({"title": title, **core.make_report(rule, orders, done), "tried": len(done), "assumed": "Written by hand", "seconds": 0, "source": "hand", "ranAt": "", "problems": []})
    print(title, len(orders), out[-1]["differ"], [(q["total"], q["member"], q["options"]) for q in out[-1]["questions"]])
json.dump(out, open("demos-by-hand.json", "w"))
