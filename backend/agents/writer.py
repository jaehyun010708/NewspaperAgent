import re

from datetime import date

from backend.llm import get_llm

from backend.schemas import (
    ArticleDraft,
    ArticleRevision
)

from backend.prompts import (
    WRITER_PROMPT,
    REVISION_PROMPT
)


# 기사 데이터 포맷팅

def format_sources(sources: list[dict]):

    if not sources:
        raise ValueError("Sources must not be empty")

    total_budget = 30000

    max_chars = max(
        4000,
        min(20000, total_budget // len(sources))
    )

    formatted = []

    for i, source in enumerate(sources, start=1):

        title = source.get("title") or ""
        url = source.get("url") or ""
        published_date = source.get("published_date") or "Unknown"

        raw_content = (source.get("raw_content") or "").strip()
        snippet = (source.get("content") or "").strip()

        content = raw_content or snippet
        content = content[:max_chars]

        text = f"""
[Source {i}]
Title: {title}
URL: {url}
Published Date: {published_date}
Content:
{content}
"""

        formatted.append(text)

    return "\n".join(formatted)

# 출처 번호 검증

def validate_citations(
    draft: ArticleDraft,
    sources: list[dict]
):

    source_count = len(sources)

    text_fields = {
        "title": draft.title,
        "summary": draft.summary,
        "highlight": draft.highlight
    }

    for i, paragraph in enumerate(
        draft.paragraphs,
        start=1
    ):
        text_fields[f"paragraph_{i}"] = paragraph

    all_citations = []
    invalid_citations = []
    uncited_paragraphs = []

    for field, text in text_fields.items():

        citations = [
            int(n)
            for n in re.findall(r"\[(\d+)\]", text)
        ]

        all_citations.extend(citations)

        for citation in citations:

            if not 1 <= citation <= source_count:

                invalid_citations.append({
                    "field": field,
                    "citation": citation
                })

        if field.startswith("paragraph_") and not citations:

            uncited_paragraphs.append(field)

    return {
        "is_valid": bool(all_citations) and not invalid_citations,
        "used_citations": sorted(set(all_citations)),
        "invalid_citations": invalid_citations,
        "uncited_paragraphs": uncited_paragraphs
    }

# Writer Agent - 초안 작성

async def writer_agent(
    query: str,
    sources: list[dict],
    language: str = "Korean"
):

    formatted_sources = format_sources(sources)

    llm = get_llm()

    chain = (
        WRITER_PROMPT
        | llm.with_structured_output(ArticleDraft)
    )

    draft = await chain.ainvoke({
        "today": date.today().isoformat(),
        "query": query,
        "sources": formatted_sources,
        "language": language
    })

    return draft

# Writer Agent - 기사 수정

async def revise_article(
    query: str,
    sources: list[dict],
    draft: ArticleDraft,
    feedback: str,
    language: str = "Korean"
):

    llm = get_llm()

    chain = (
        REVISION_PROMPT
        | llm.with_structured_output(ArticleRevision)
    )

    revised = await chain.ainvoke({
        "today": date.today().isoformat(),
        "query": query,
        "sources": format_sources(sources),
        "draft": draft.model_dump_json(indent=2),
        "feedback": feedback,
        "language": language
    })

    return revised