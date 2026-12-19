"""Tests for the parts that need no API key. Run with: pytest"""
import json
from pathlib import Path
import core

DEMOS = json.loads((Path(__file__).parent / "demos.json").read_text(encoding="utf-8"))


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
