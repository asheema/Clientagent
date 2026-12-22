"""Evidence-aware client intake with deterministic recovery for common discovery formats."""
import json
import re
from app.models import ClientProfile
from app.services.llm import llm


FIELDS = [
    "company_name", "industry", "problem", "goals",
    "budget", "timeline", "stakeholders"
]


def _clean(value):
    if value is None:
        return None
    value = re.sub(r"\s+", " ", str(value)).strip(" \t\r\n-:;,.")
    return value or None


def _sentences(text):
    # Keep sentence-level evidence while tolerating line breaks and bullets.
    raw = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [_clean(x.lstrip("•*- ").strip()) for x in raw if _clean(x.lstrip("•*- ").strip())]


def _first_matching(sentences, patterns):
    for sentence in sentences:
        if any(re.search(pattern, sentence, re.I) for pattern in patterns):
            return sentence
    return None


def _deterministic_extract(transcript):
    sentences = _sentences(transcript)
    text = transcript
    result = {}
    evidence = {}

    # Company: explicit labels and common "X is a..." discovery phrasing.
    company = None
    m = re.search(r"(?im)^\s*(?:client|company|organisation|organization)\s*[:\-]\s*([^\n]+)", text)
    if m:
        company = _clean(m.group(1))
    if not company:
        m = re.search(r"\b([A-Z][A-Za-z0-9&'., -]{1,60}?)\s+is\s+(?:a|an|the)\b", text)
        if m:
            candidate = _clean(m.group(1))
            if candidate and len(candidate.split()) <= 8:
                company = candidate
    if company:
        result["company_name"] = company
        evidence["company_name"] = [company]

    # Industry is only populated when the transcript gives a clear business descriptor.
    industry_sentence = _first_matching(sentences, [
        r"\b(food|beverage)\s+(?:distributor|distribution|manufacturer|retailer)",
        r"\b(distributor|distribution company|manufacturer|retailer|healthcare provider|"
        r"hospital|school|university|bank|insurance company|logistics company|"
        r"construction company|software company|IT services company)\b",
        r"\bindustry\s*[:\-]"
    ])
    if industry_sentence:
        if re.search(r"\bfood\s+distributor|\bfood\s+distribution", industry_sentence, re.I):
            industry = "Food distribution"
        elif re.search(r"\bbeverage\s+distributor|\bbeverage\s+distribution", industry_sentence, re.I):
            industry = "Beverage distribution"
        else:
            m = re.search(r"\bindustry\s*[:\-]\s*(.+)", industry_sentence, re.I)
            industry = _clean(m.group(1)) if m else industry_sentence
        result["industry"] = industry
        evidence["industry"] = [industry_sentence]

    problem_sentence = _first_matching(sentences, [
        r"\b(biggest problem|main problem|primary challenge|main challenge|problem is|challenge is)\b",
        r"\b(causing|results? in|leading to)\b.*\b(errors?|mistakes?|delays?|costs?|inefficien)"
    ])
    if problem_sentence:
        result["problem"] = problem_sentence
        evidence["problem"] = [problem_sentence]

    # Goals: capture explicit wants/objectives and desired outcomes.
    goal_sentences = []
    goal_patterns = [
        r"\b(we want|we would like|our goal|objective is|aim to|need a|need to|"
        r"would help|success would|success look like|looking for)\b",
        r"\b(reduce|improve|increase|central(?:ized)? dashboard|low.stock alerts?|"
        r"delayed.order|faster visibility)\b"
    ]
    for sentence in sentences:
        if any(re.search(p, sentence, re.I) for p in goal_patterns):
            if sentence not in goal_sentences:
                goal_sentences.append(sentence)
    if goal_sentences:
        result["goals"] = goal_sentences[:12]
        evidence["goals"] = goal_sentences[:12]

    budget_sentence = _first_matching(sentences, [
        r"\b(budget|cost estimate|pricing|funding|approved spend)\b"
    ])
    if budget_sentence:
        result["budget"] = budget_sentence
        evidence["budget"] = [budget_sentence]

    timeline_sentence = _first_matching(sentences, [
        r"\b(timeline|deadline|pilot|launch|go.live|weeks?|months?|by\s+\w+)\b"
    ])
    if timeline_sentence:
        result["timeline"] = timeline_sentence
        evidence["timeline"] = [timeline_sentence]

    # Stakeholders: extract named roles and/or explicit user counts.
    stakeholder_sentences = []
    for sentence in sentences:
        if re.search(r"\b(stakeholder|users?|staff|employees?|manager|team|coordinator|"
                     r"warehouse|operations|sales|decision.maker|sponsor)\b", sentence, re.I):
            stakeholder_sentences.append(sentence)
    if stakeholder_sentences:
        result["stakeholders"] = stakeholder_sentences[:12]
        evidence["stakeholders"] = stakeholder_sentences[:12]

    result["evidence"] = evidence
    return result


def _normalise_list(value):
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    return []


class IntakeAgent:
    name = "Intake Agent"

    def run(self, transcript: str) -> ClientProfile:
        transcript = transcript or ""
        extracted = _deterministic_extract(transcript)

        # Ask Groq for richer structured extraction, then retain deterministic
        # evidence-backed values whenever the model omits a field.
        data = {}
        if llm.available:
            system = (
                "You are a careful client-discovery analyst. Extract facts from the "
                "entire transcript, including facts stated in narrative paragraphs, "
                "Q&A dialogue, bullet lists and tables converted to text. Do not require "
                "labelled fields. Return one JSON object with keys: company_name, industry, "
                "problem, goals, budget, timeline, stakeholders, constraints, ambiguities, "
                "evidence. goals, stakeholders, constraints and ambiguities must be arrays "
                "of strings. evidence must map field names to arrays of short supporting "
                "verbatim excerpts. Treat explicit statements such as 'no approved budget' "
                "as known budget status, not as an absent field. Treat approximate timelines "
                "and approximate stakeholder counts as known but qualified. Never invent "
                "a numeric budget, final date, names, or commitments. Use null or [] only "
                "when the transcript provides no information."
            )
            try:
                raw = llm.ask(system, transcript, json_mode=True)
                parsed = json.loads(raw or "{}")
                if isinstance(parsed, dict):
                    data = parsed
            except Exception:
                data = {}

        # Fill missing model values with deterministic transcript extraction.
        for key in FIELDS:
            value = data.get(key)
            fallback = extracted.get(key)
            if key in ("goals", "stakeholders"):
                data[key] = _normalise_list(value) or _normalise_list(fallback)
            elif not _clean(value):
                data[key] = fallback
            else:
                data[key] = _clean(value)

        data["constraints"] = _normalise_list(data.get("constraints"))
        data["ambiguities"] = _normalise_list(data.get("ambiguities"))

        merged_evidence = extracted.get("evidence", {}).copy()
        model_evidence = data.get("evidence", {})
        if isinstance(model_evidence, dict):
            for key, snippets in model_evidence.items():
                values = _normalise_list(snippets)
                if values:
                    merged_evidence[key] = list(dict.fromkeys(
                        merged_evidence.get(key, []) + values
                    ))
        data["evidence"] = merged_evidence

        # Mark a field missing only when no useful information was extracted.
        # A disclosed "not approved yet" budget and approximate timeline are known statuses.
        data["missing_fields"] = [
            key for key in FIELDS
            if not data.get(key)
        ]

        try:
            return ClientProfile.model_validate(data)
        except Exception:
            safe = {key: data.get(key) for key in FIELDS}
            safe.update({
                "constraints": data.get("constraints", []),
                "ambiguities": data.get("ambiguities", []),
                "evidence": data.get("evidence", {}),
                "missing_fields": data.get("missing_fields", FIELDS.copy())
            })
            return ClientProfile.model_validate(safe)
