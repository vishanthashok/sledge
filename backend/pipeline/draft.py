from __future__ import annotations

import json

from pipeline.laws import LawCitation
from pipeline.llm import call_claude_json
from schemas import Analysis, Comp, ProtestDraft, SubjectProperty

DRAFT_SYSTEM_PROMPT = """You draft formal Travis County, Texas residential property tax protests.
STRICT RULES:
1. Return ONLY valid JSON matching:
   {
     "summary": string,
     "grounds": string,
     "talking_points": [string, string, string, string, string],
     "how_to_file": string,
     "full_text_markdown": string
   }
2. Use ONLY numbers, addresses, dates, statutory excerpts, and URLs present in the verified JSON provided to you. NEVER invent or extrapolate any number, dollar figure, sqft, date, address, or URL.
3. If a value is NOT_FOUND or null, state that it was not available from public records and recommend that the homeowner attach their official TCAD Notice of Appraised Value when filing. NEVER claim that a TCAD notice or any other document is already attached.
4. Grounds MUST cite both:
   - Over market value (Texas Tax Code Sec. 41.41)
   - Unequal appraisal (Texas Tax Code Sec. 41.41 and Sec. 41.43(b)(3))
   When `legal_authorities` contains live Tavily-retrieved statutory or TCAD/Comptroller URLs, cite those exact URLs inline in `grounds`, `how_to_file`, and `full_text_markdown` (e.g. `[Texas Tax Code Sec. 41.41](url)`).
5. `talking_points` MUST contain exactly 5 concise, high-impact points for the informal hearing with the TCAD appraiser.
6. `how_to_file` MUST mention filing via the TCAD online portal or Texas Comptroller Form 50-132, and state the deadline: May 15 or 30 days after the notice was delivered, whichever is later.
7. `full_text_markdown` MUST be a complete, concise (~300-450 words), ready-to-submit protest letter addressed to the Travis Central Appraisal District, including a clean Markdown table of the verified comparable sales, the calculation using ONLY the verified numbers, the requested value, any homestead cap note if `homestead_cap_flag` is true, and inline citations to the live `legal_authorities` URLs when provided.
8. Ensure all newlines inside JSON strings are properly escaped as \\n so the output is strictly valid JSON.
"""


async def run_draft_step(
    subject: SubjectProperty,
    comps: list[Comp],
    analysis: Analysis,
    verifier_issues: list[str],
    legal_authorities: list[LawCitation] | None = None,
) -> ProtestDraft:
    verified_payload = {
        "subject": subject.model_dump(),
        "comps": [c.model_dump() for c in comps],
        "analysis": analysis.model_dump(),
        "verifier_issues": verifier_issues,
        "legal_authorities": [c.model_dump() for c in (legal_authorities or [])],
    }

    user_prompt = (
        "Draft the Travis County property tax protest JSON using ONLY the verified data below.\n\n"
        f"VERIFIED DATA JSON:\n{json.dumps(verified_payload, indent=2)}"
    )

    draft = await call_claude_json(
        system_prompt=DRAFT_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=ProtestDraft,
        max_tokens=6144,
    )
    return draft
