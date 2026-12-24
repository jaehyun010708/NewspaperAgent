from datetime import date

from backend.llm import get_llm

from backend.schemas import (
    ArticleDraft,
    CritiqueResult
)

from backend.prompts import CRITIQUE_PROMPT

from backend.agents.writer import (
    format_sources,
    validate_citations
)


async def critique_agent(
    query: str,
    draft: ArticleDraft,
    sources: list[dict]
):

    # 1. Python 기반 출처 번호 검증
    validation = validate_citations(
        draft=draft,
        sources=sources
    )

    # 2. 규칙 기반 검증 실패
    if not validation["is_valid"]:

        feedback = []

        for error in validation["invalid_citations"]:

            feedback.append(
                f"{error['field']} contains invalid "
                f"citation [{error['citation']}]. "
                f"Valid source numbers are 1 to {len(sources)}."
            )

        if not validation["used_citations"]:

            feedback.append(
                "The article contains no citations. "
                "Add valid citations to supported factual claims."
            )

        return {
            "approved": False,
            "feedback": "\n".join(feedback),
            "review_type": "rule_based",
            "validation": validation
        }

    # 3. LLM 평가 Chain 구성
    llm = get_llm()

    chain = (
        CRITIQUE_PROMPT
        | llm.with_structured_output(CritiqueResult)
    )

    # 4. 기사 품질 평가
    result = await chain.ainvoke({
        "today": date.today().isoformat(),
        "query": query,
        "sources": format_sources(sources),
        "draft": draft.model_dump_json(indent=2)
    })

    # 5. 피드백 정리
    feedback = result.feedback.strip()

    if not result.approved and not feedback:

        feedback = (
            "Review the article against the original sources "
            "and correct any unsupported claims or citations."
        )

    return {
        "approved": result.approved,
        "feedback": "" if result.approved else feedback,
        "review_type": "llm",
        "validation": validation
    }