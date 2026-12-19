"""The pages and checks that work without any key."""
from fastapi.testclient import TestClient
import app

site = TestClient(app.app)


def test_the_page_opens_and_names_every_saved_rule():
    page = site.get("/")
    assert page.status_code == 200
    for demo in app.DEMOS:
        assert demo["title"] in page.text


def test_the_agent_guide_points_at_this_site():
    guide = site.get("/agent.md").text
    assert "/api/agent" in guide and "/api/clearer" in guide and "SITE/" not in guide


def test_bad_rules_get_a_clear_message():
    assert "dollar amount" in site.post("/api/run", json={"rule": "Members get ten percent off"}).json()["error"]
    assert site.post("/api/run", json={"rule": "Orders over $50 ship free", "code": "x = 1"}).status_code == 400
