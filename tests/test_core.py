"""Tests for the parts that need no API key. Run with: pytest"""
import json
from pathlib import Path
import core

DEMOS = json.loads((Path(__file__).parent.parent / "demos.json").read_text(encoding="utf-8"))


def test_saved_code_gives_the_saved_prices():
    for demo in DEMOS:
        for version in demo["versions"]:
            space = {}
            exec(version["code"], space)
            for order, saved in zip(demo["orders"], version["results"]):
                assert abs(space["price"](*order) - saved) < 0.011, (demo["title"], version["id"], order)


def test_every_question_tells_versions_apart():
    for demo in DEMOS:
        assert demo["questions"]
        for question in demo["questions"]:
            assert len(set(question["options"])) > 1


def test_every_saved_version_ran_in_its_own_sandbox():
    boxes = [v["sandbox"] for demo in DEMOS for v in demo["versions"]]
    assert all(boxes) and len(set(boxes)) == len(boxes)


def test_code_without_a_price_function_is_refused():
    assert core.check_code("x = 1") is not None
    assert core.check_code("def price(amount, member):\n    return amount") is None


def test_a_reading_cannot_include_the_limit_when_the_rule_says_over():
    assert core.breaks_limit("The discount starts at $50 or more", "Orders over $50 ship free")
    assert not core.breaks_limit("The discount starts at $50 or more", "Orders of $50 or more ship free")


def test_ai_code_that_forgets_to_import_math_still_runs():
    code = core.parse_function("```python\ndef price(amount, member):\n    return math.ceil(amount)\n```")
    space = {}
    exec(code, space)
    assert space["price"](1.5, False) == 2


def test_the_rule_decides_what_is_counted():
    assert core.find_unit("Coffee $4, buy 2 get 1 free") == "coffee"
    assert core.find_unit("Parking is $3 per hour") == "hour"
    assert core.find_unit("Orders over $50 ship free") == "dollar"


def test_rules_we_cannot_check_get_a_clear_message():
    assert "day" in core.cannot_check("Haircuts are $30. Tuesdays are 20% off.")
    assert "student and senior" in core.cannot_check("Students get $5 off. Seniors get 10% off.")
    for demo in DEMOS:
        assert core.cannot_check(demo["rule"]) is None
    for rule in ("VIP members get $5 off", "Staff members pay $4", "First hour of parking is free, then $3 per hour. Residents pay half price.",
                 "Shirts are $20 each. Buy 3 or more and get $5 off. Members get 10% off.", "Gym day pass is $25, or $100 for 5 days. Seniors get 20% off."):
        assert core.cannot_check(rule) is None, rule
