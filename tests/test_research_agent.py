from types import SimpleNamespace
from app.agents import research as research_module


def test_research_retries_without_industry_filter(monkeypatch):
    calls = []

    class FakeIndex:
        def search(self, query, source_type="proposal", industry=None):
            calls.append(industry)
            if industry:
                return []
            return [{"text": "Relevant reference", "metadata": {}, "distance": 0.2}]

    monkeypatch.setattr(research_module, "index", FakeIndex())
    profile = SimpleNamespace(
        industry="Food distribution",
        problem="Order tracking is fragmented",
        goals=["Improve order visibility"],
    )
    hits = research_module.ResearchAgent().run(profile, "Discovery transcript")
    assert hits
    assert calls == ["Food distribution", None]
