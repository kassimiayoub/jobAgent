from test_profile import client, directory, save
from app.matching.provider import Selection
from pydantic import ValidationError
import pytest

BASE = "/api/profile/discovery"


def test_matching_lifecycle(client):
    class Fake:
        model = "synthetic"
        calls = 0

        async def available(self):
            return True

        async def select(self, requirements, evidence):
            self.calls += 1
            assert "Python" in evidence
            assert "private@example.org" not in str(evidence)
            if self.calls == 1:
                raise ValueError("malformed")
            return requirements[:1]

    provider = Fake()
    client.app.state.provider = provider
    save(client, "email", "private@example.org")
    save(client, "skill", "Python")
    save(client, "project", "Example API", fields={"technologies": "Python"})
    key = client.post(
        BASE + "/jobs/manual",
        json={
            "url": "https://example.org/test",
            "title": "Backend intern",
            "description": "Required: Python and Docker. Preferred: SQL. English. 6 months.",
        },
    ).json()["id"]
    path = f"{BASE}/jobs/{key}"

    def analyze(extra=""):
        r = client.post(path + "/analyze" + extra, json={})
        assert r.is_success
        return r.json()

    a = analyze()
    assert a["matching"] == ["Python"] and set(a["missing"]) == {"Docker", "SQL"}
    assert (
        a["projects"] == ["Example API"]
        and 0 < a["score"] < 100
        and provider.calls == 0
    )
    client.post(path + "/state", json={"state": "shortlisted"})
    assert analyze()["status"] == "Fallback"
    assert analyze()["status"] == "Fallback" and provider.calls == 1
    assert analyze("?retry=true")["status"] == "AI assisted"
    assert analyze()["highlights"] and provider.calls == 2
    assert (
        client.get(BASE + "/jobs?sort=match_score").json()["items"][0]["match_score"]
        == a["score"]
    )
    assert client.get(BASE + "/agent").json()["connection"] == "Connected"
    save(client, "skill", "Docker")
    assert client.get(path).json()["analysis"] is None
    assert analyze()["score"] > a["score"]


def test_strict_model_selection():
    with pytest.raises(ValidationError):
        Selection.model_validate({"requirements": ["1"], "command": "send"})


def test_ollama_contract_and_invalid_response(monkeypatch):
    import asyncio
    import json
    import httpx
    from app.matching.provider import Ollama

    calls = []

    def respond(req):
        payload = json.loads(req.content)
        calls.append(payload)
        return httpx.Response(
            200, json={"message": {"content": '{"requirements":[99]}'}}
        )

    transport = httpx.MockTransport(respond)
    client_class = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client_class(transport=transport, **kwargs),
    )
    with pytest.raises(ValueError):
        asyncio.run(Ollama().select(["Required · Python"], ["Python"]))
    assert len(calls) == 2
    assert calls[0]["keep_alive"] == 0 and calls[0]["think"] is False
    assert calls[0]["options"]["num_ctx"] == 2048
