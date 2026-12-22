"""Semantic retrieval for relevant proposal references."""
from app.services.vector_store import index


class ResearchAgent:
    name = "Research Agent"

    def run(self, profile, transcript):
        goals = " ".join(profile.goals or [])
        query_parts = [
            profile.industry or "",
            profile.problem or "",
            goals,
            (transcript or "")[:1800],
        ]
        query = " ".join(part for part in query_parts if part).strip()

        if not query:
            return []

        # Prefer same-industry references when available.
        hits = index.search(
            query,
            source_type="proposal",
            industry=profile.industry,
        )

        # Industry labels in uploaded filenames may differ from the
        # client's extracted industry. Broaden retrieval before returning empty.
        if not hits and profile.industry:
            hits = index.search(
                query,
                source_type="proposal",
                industry=None,
            )

        return hits
