from datetime import date

from backend.llm import get_llm
from backend.schemas import CuratedSources
from backend.prompts import CURATOR_PROMPT

# 기사 포맷팅 함수

def format_candidates(candidates: list[dict]):

    formatted = []

    for i, article in enumerate(candidates, start=1):

        title = article.get("title") or ""
        url = article.get("url") or ""
        content = (article.get("content") or "")[:1000]
        published_date = article.get("published_date") or "Unknown"
        score = article.get("score") or 0

        text = f"""
[Article {i}]
Title: {title}
URL: {url}
Published Date: {published_date}
Search Score: {score:.4f}
Content: {content}
"""

        formatted.append(text)

    return "\n".join(formatted)

# 이미지 포맷팅 함수

def format_images(images: list[dict]):

    formatted = []

    for i, image in enumerate(images, start=1):

        url = image.get("url") or ""
        description = image.get("description") or ""

        text = f"""
[Image {i}]
URL: {url}
Description: {description}
"""

        formatted.append(text)

    return "\n".join(formatted)

# URL 검증 함수

def validate_selection(
    selection: CuratedSources,
    candidates: list[dict],
    images: list[dict],
    max_sources: int = 5
):

    candidate_map = {
        article["url"]: article
        for article in candidates
    }

    selected_sources = []
    invalid_urls = []
    seen = set()

    # 기사 URL 검증 및 중복 제거
    for url in selection.urls:

        url = url.strip()

        if not url or url in seen:
            continue

        seen.add(url)

        if url in candidate_map:

            selected_sources.append(
                candidate_map[url]
            )

        else:
            invalid_urls.append(url)

    # 최대 기사 개수 제한
    selected_sources = selected_sources[:max_sources]

    # 이미지 URL 검증
    valid_image_urls = {
        image["url"]
        for image in images
    }

    image_url = selection.image_url.strip()

    if image_url not in valid_image_urls:
        image_url = ""

    return {
        "sources": selected_sources,
        "image_url": image_url,
        "invalid_urls": invalid_urls
    }

# 최종 Curator Agent

async def curator_agent(
    query: str,
    candidates: list[dict],
    images: list[dict],
    max_sources: int = 5,
    min_sources: int = 3
):

    if not 1 <= min_sources <= max_sources:
        raise ValueError("Invalid source limits")

    # 후보 기사 없음
    if not candidates:

        return {
            "sources": [],
            "image_url": "",
            "invalid_urls": [],
            "retry_search": True
        }

    # LLM 입력 데이터 구성
    formatted_candidates = format_candidates(candidates)
    formatted_images = format_images(images)

    # Chain 구성
    llm = get_llm()

    chain = (
        CURATOR_PROMPT
        | llm.with_structured_output(CuratedSources)
    )

    # LLM 호출
    selection = await chain.ainvoke({
        "today": date.today().isoformat(),
        "query": query,
        "candidates": formatted_candidates,
        "images": formatted_images,
        "max_sources": max_sources
    })

    # 출력 검증
    validated = validate_selection(
        selection=selection,
        candidates=candidates,
        images=images,
        max_sources=max_sources
    )

    # 재검색 필요 여부 판단
    retry_search = len(validated["sources"]) < min_sources

    return {
        **validated,
        "retry_search": retry_search
    }