import asyncio

from functools import lru_cache
from langchain_tavily import TavilySearch

from backend.config import load_env


load_env()

TIME_RANGES = ["day", "week", "month", "year"]

# Search Tool 생성
@lru_cache(maxsize=4)
def get_search_tool(time_range: str = "week"):

    return TavilySearch(
        topic="news",
        max_results=8,
        time_range=time_range,
        include_raw_content="text",
        include_images=True,
        include_image_descriptions=True,
        include_favicon=True
    )

# 검색 기간 확장
def widen(time_range: str):

    idx = TIME_RANGES.index(time_range)

    if idx == len(TIME_RANGES) - 1:
        return None

    return TIME_RANGES[idx + 1]

# 단일 검색 -> Query가 한개밖에 없을 때. 
# 이 함수를 다중 검색 함수 안에 넣을 것임.
async def search(
    query: str,
    time_range: str = "week"
):

    tool = get_search_tool(time_range)

    result = await tool.ainvoke({
        "query": query
    })

    if not isinstance(result, dict):
        raise RuntimeError("Invalid search response")

    if result.get("error"):
        raise RuntimeError(result["error"])

    if not isinstance(result.get("results"), list):
        raise RuntimeError("Missing or invalid search results")

    return result

# 비동기 다중 검색
async def search_all(
    queries: list[str],
    time_range: str = "week"
):

    tasks = [
        search(query, time_range)
        for query in queries
    ]

    responses = await asyncio.gather(
        *tasks,
        return_exceptions=True
    )

    results = []
    errors = []

    for query, response in zip(queries, responses):

        if isinstance(response, Exception):

            errors.append({
                "query": query,
                "error": str(response)
            })

        else:
            results.append(response)

    return {
        "results": results,
        "errors": errors
    }

# 검색 결과 병합
def merge_results(
    results: list[dict],
    max_articles: int = 15,
    max_images: int = 10
):

    unique_articles = {}
    unique_images = {}

    for result in results:

        # 기사 중복 제거
        for article in result.get("results", []):

            url = article.get("url") or ""
            score = article.get("score") or 0

            if not url.startswith(("http://", "https://")):
                continue

            if (
                url not in unique_articles
                or score > (unique_articles[url].get("score") or 0)
            ):
                unique_articles[url] = article

        # 이미지 중복 제거
        for image in result.get("images") or []:

            if isinstance(image, str):
                url = image
                description = ""

            elif isinstance(image, dict):
                url = image.get("url") or ""
                description = image.get("description") or ""

            else:
                continue

            if not url.startswith(("http://", "https://")):
                continue

            if url not in unique_images:

                unique_images[url] = {
                    "url": url,
                    "description": description
                }

    candidates = sorted(
        unique_articles.values(),
        key=lambda article: article.get("score") or 0,
        reverse=True
    )[:max_articles]

    images = list(unique_images.values())[:max_images]

    return {
        "candidates": candidates,
        "images": images
    }

# 최종 Search Agent
async def search_agent(
    queries: list[str],
    time_range: str = "week",
    max_retries: int = 2,
    min_articles: int = 5
):

    if not queries:
        raise ValueError("queries must not be empty")

    if time_range not in TIME_RANGES:
        raise ValueError("Invalid time range")

    if not 1 <= min_articles <= 15:
        raise ValueError("min_articles must be between 1 and 15")

    if max_retries < 0:
        raise ValueError("max_retries must not be negative")

    retry_count = 0
    all_results = []

    while True:

        print(f"검색 기간: {time_range}")

        batch = await search_all(queries, time_range)

        all_results.extend(batch["results"])

        merged = merge_results(all_results)

        candidates = merged["candidates"]
        images = merged["images"]
        errors = batch["errors"]

        print(f"현재 기사 수: {len(candidates)}개")

        # 최소 기사 개수 충족
        if len(candidates) >= min_articles:

            status = "success" if not errors else "partial_success"
            break

        # API 오류 처리
        if errors:

            if not candidates:
                raise RuntimeError(f"Search failed: {errors}")

            status = "partial_success"
            break

        # 다음 검색 기간
        next_range = widen(time_range)

        # 재검색 종료 조건
        if retry_count >= max_retries or next_range is None:

            status = "insufficient_results" if candidates else "no_results"
            break

        # 검색 기간 확장
        print(f"검색 기간 확장: {time_range} -> {next_range}")

        time_range = next_range
        retry_count += 1

    return {
        "candidates": candidates,
        "images": images,
        "time_range": time_range,
        "retry_count": retry_count,
        "errors": errors,
        "status": status
    }