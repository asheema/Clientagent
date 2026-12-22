import json
from app.services.llm import llm

class WriterAgent:
    name='Writer Agent'
    def create_outline(self,profile,context):
        if llm.available:
            instruction = (
                "You are a proposal architect. Independently determine the most useful "
                "proposal structure for this specific client. Derive section titles and "
                "their order from the discovery facts, project complexity, risks, and "
                "relevant reference examples. Do not follow or reproduce a fixed template "
                "and do not force irrelevant sections. Ensure the outline gives the reader "
                "enough information to understand the client's situation, the recommended "
                "approach, delivery and dependencies, commercial considerations when known, "
                "and the decision or next steps. Keep it concise and client-specific. "
                "Return JSON with an 'outline' array of section-title strings."
            )
            raw=llm.ask(
                instruction,
                json.dumps({
                    'verified_client_facts':profile.model_dump(),
                    'reference_excerpts':[x['text'][:700] for x in context]
                }),
                json_mode=True
            )
            try:
                arr=json.loads(raw or '{}').get('outline',[])
                if isinstance(arr,list) and arr:
                    return [str(x).strip() for x in arr if str(x).strip()]
            except Exception:
                pass
        # Safe offline fallback only; with Groq configured the structure is
        # generated dynamically from the client profile and retrieved examples.
        return [
            'Cover',
            'Client Situation and Desired Outcomes',
            'Recommended Approach',
            'Delivery Plan and Dependencies',
            'Commercial Considerations',
            'Next Steps'
        ]
    def write(self,profile,transcript,context,outline):
        if not llm.available:
            return {s: self._fallback(s,profile) for s in outline}
        payload={'verified_client_facts':profile.model_dump(),'transcript':transcript,'reference_excerpts':[{'source':x['metadata'].get('filename'),'text':x['text']} for x in context],'outline':outline}
        raw=llm.ask('You are a senior business proposal writer. Create polished, specific proposal section content. Use transcript facts as the source of truth. Past proposals are style/context examples, never evidence about this client. Do not invent prices, dates, metrics, guarantees, named stakeholders, or commitments. If budget/timeline is missing, state that it must be confirmed and provide no fabricated range. Distinguish proposed recommendations from client-stated facts. Return JSON object mapping each exact outline title to its section text. Place essential scope, delivery, commercial, risk, and decision information only where relevant and supported by the discovery facts.',json.dumps(payload),temperature=0.3,json_mode=True)
        try:
            data=json.loads(raw or '{}')
            return {s:str(data.get(s,'To be confirmed with the client.')) for s in outline}
        except Exception:return {s:'Draft content requires regeneration. No client facts have been assumed.' for s in outline}
    def revise_section(self,section,old_text,instruction,profile,transcript,context):
        if not llm.available:return old_text+'\n\nRevision requested: '+instruction+'\nPlease configure GROQ_API_KEY to apply an AI revision.'
        return llm.ask('Revise only the requested proposal section. Preserve all other sections. Do not introduce unsupported facts, budget figures, deadlines, or commitments. Return only the revised section text.',json.dumps({'section':section,'current_text':old_text,'requested_change':instruction,'client_facts':profile.model_dump(),'transcript':transcript,'references':[x['text'] for x in context]}),temperature=0.25) or old_text
    def _fallback(self,section,p):
        if section.lower()=='cover':return f"Proposal for {p.company_name or '[Client name to confirm]'}\nPrepared following discovery discussion."
        if 'executive' in section.lower():return f"This proposal addresses the client's stated needs: {p.problem or 'problem statement requires confirmation'}. Goals: {', '.join(p.goals) if p.goals else 'to be confirmed'} ."
        if 'timeline' in section.lower():return f"Timeline: {p.timeline or 'Not specified in the transcript; confirm with the client before committing.'}"
        if 'budget' in section.lower():return f"Budget range: {p.budget or 'Not specified in the transcript; commercial scope and budget require confirmation.'}"
        if 'next' in section.lower():return 'Confirm missing discovery details, validate scope and stakeholders, then agree the delivery plan and commercial terms.'
        return f"This section should be completed from verified discovery facts. {p.problem or 'The client problem requires clarification.'}"
