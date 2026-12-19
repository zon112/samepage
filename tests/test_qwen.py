"""Runs our Qwen Cloud code against a stand-in, because we had no key. Nothing here contacts Qwen Cloud."""
import asyncio, json
import httpx
import pytest
import qwen_cloud, services


def test_the_request_has_the_right_shape():
    seen = []

    def check(request):
        seen.append(request)
        return qwen_cloud.stand_in(request)

    asyncio.run(qwen_cloud.ask("Return only the function", check))
    assert str(seen[0].url) == qwen_cloud.URL + "/chat/completions"
    assert seen[0].headers["authorization"].startswith("Bearer ")
    assert json.loads(seen[0].content)["model"] == qwen_cloud.MODEL


def test_the_whole_path_runs_and_says_it_is_simulated():
    d = asyncio.run(services.qwen_demo())
    assert d["simulated"] is True
    assert d["code_problem"] is None
    assert len(d["step_2_readings"]) == len(qwen_cloud.SHOP["versions"][1:4])


def test_a_refusal_is_reported():
    with pytest.raises(qwen_cloud.QwenError, match="401"):
        asyncio.run(qwen_cloud.ask("hi", lambda request: httpx.Response(401, text="bad key")))


def test_without_a_key_nothing_is_sent(monkeypatch):
    monkeypatch.delenv("QWEN_API_KEY", raising=False)
    with pytest.raises(qwen_cloud.QwenError, match="not set"):
        asyncio.run(qwen_cloud.ask("hi"))
