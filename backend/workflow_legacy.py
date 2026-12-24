# 실행 흐름 자체를 별도의 파일로 분리...?
# main에서 모든 Agent들을 다 실행하는 것이 힘들어서..?

from backend.agents.assignment import assignment_agent
from backend.agents.search import (
    search_agent,
    widen,
    merge_results
)

from backend.agents.curator import curator_agent
from backend.agents.writer import (
    writer_agent,
    validate_citations,
    revise_article
)

from backend.agents.critique import critique_agent
from backend.schemas import ArticleDraft
from backend.agents.illustrator import illustrator_agent
from backend.agents.designer import designer_agent

import asyncio

from backend.agents.editor import (
    prepare_edition_articles,
    editor_agent
)

from backend.agents.publisher import (
    publish_edition
)


# Curator 기반 재검색

async def curate_with_retry(
    query: str,
    queries: list[str],
    initial_search_result: dict,
    max_retries: int = 2,
    min_sources: int = 3,
    max_sources: int = 5
):

    if max_retries < 0:
        raise ValueError("max_retries must not be negative")

    retry_count = 0
    search_result = initial_search_result

    while True:

        # Curator 실행
        curated = await curator_agent(
            query=query,
            candidates=search_result["candidates"],
            images=search_result["images"],
            min_sources=min_sources,
            max_sources=max_sources
        )

        print(
            f"선별된 기사 수: "
            f"{len(curated['sources'])}개"
        )

        # 충분한 기사 확보
        if not curated["retry_search"]:

            status = "success"
            break

        # API 오류 확인
        if search_result.get("errors"):

            status = "search_error"
            break

        # 재검색 가능 여부
        next_range = widen(search_result["time_range"])

        if retry_count >= max_retries or next_range is None:

            status = "insufficient_sources"
            break

        # 기간 확장 후 재검색
        print(
            f"Curator 재검색 요청: "
            f"{search_result['time_range']} -> {next_range}"
        )

        new_result = await search_agent(
            queries=queries,
            time_range=next_range,
            max_retries=0
        )

        # 기존 결과 및 신규 결과 병합
        merged = merge_results([
            {
                "results": search_result["candidates"],
                "images": search_result["images"]
            },
            {
                "results": new_result["candidates"],
                "images": new_result["images"]
            }
        ])

        search_result = {
            **new_result,
            **merged
        }

        retry_count += 1

    return {
        **curated,
        "time_range": search_result["time_range"],
        "curator_retry_count": retry_count,
        "status": status
    }


async def review_with_retry(
    query: str,
    draft: ArticleDraft,
    sources: list[dict],
    max_revisions: int = 2
):

    if max_revisions < 0:
        raise ValueError("max_revisions must not be negative")

    revision_count = 0
    current_draft = draft
    history = []

    while True:

        print(f"\n[Critique Agent - Round {revision_count + 1}]")

        # 1. 현재 기사 평가
        review = await critique_agent(
            query=query,
            draft=current_draft,
            sources=sources
        )

        print("승인 여부:", review["approved"])
        print("평가 방식:", review["review_type"])

        # 2. 평가 이력 저장
        history.append({
            "revision_count": revision_count,
            "draft": current_draft,
            "review": review
        })

        # 3. 기사 승인
        if review["approved"]:

            status = "approved"
            break

        # 4. 최대 수정 횟수 도달
        if revision_count >= max_revisions:

            status = "revision_limit_reached"
            break

        # 5. Writer Agent 수정 요청
        print(f"\n[Writer Agent - Revision {revision_count + 1}]")
        print("Feedback:", review["feedback"])

        revised = await revise_article(
            query=query,
            sources=sources,
            draft=current_draft,
            feedback=review["feedback"]
        )

        print("수정 사항:", revised.message)

        # 6. 현재 기사 업데이트
        current_draft = revised

        revision_count += 1

    return {
        "draft": current_draft,
        "approved": review["approved"],
        "status": status,
        "revision_count": revision_count,
        "review": review,
        "history": history
    }

# 전체 Agent 실행 함수

async def run_workflow(topic: str):

    if not topic.strip():
        raise ValueError("Topic must not be empty")

    # 1. Assignment Agent
    print("\n[Assignment Agent]")

    assignment_result = await assignment_agent(
        query=topic,
        count=3
    )

    queries = assignment_result["queries"]

    for query in queries:
        print("-", query)

    # 2. Search Agent
    print("\n[Search Agent]")

    search_result = await search_agent(
        queries=queries,
        time_range="week",
        max_retries=2,
        min_articles=5
    )

    # 3. Curator Agent
    print("\n[Curator Agent]")

    curator_result = await curate_with_retry(
        query=topic,
        queries=queries,
        initial_search_result=search_result,
        max_retries=2,
        min_sources=3,
        max_sources=5
    )

    result = {
        "topic": topic,
        "assignment": assignment_result,
        "search": search_result,
        "curator": curator_result,
        "writer": None,
        "critique": None,
        "illustrator": None,
        "designer": None
    }

    # 출처 확보 실패 시 실행 중단
    if curator_result["status"] != "success":

        print("충분한 출처를 확보하지 못했습니다.")

        result["status"] = curator_result["status"]

        return result

    # 4. Writer Agent
    print("\n[Writer Agent]")

    sources = curator_result["sources"]

    draft = await writer_agent(
        query=topic,
        sources=sources,
        language="Korean"
    )

    validation = validate_citations(
        draft=draft,
        sources=sources
    )

    result["writer"] = {
        "draft": draft,
        "validation": validation
    }

    # 5. Critique Agent 및 자동 수정 반복
    print("\n[Article Review]")

    critique_result = await review_with_retry(
        query=topic,
        draft=draft,
        sources=sources,
        max_revisions=2
    )

    result["critique"] = critique_result

    result["status"] = critique_result["status"]

    # 6. 기사 승인 여부 확인
    if not critique_result["approved"]:

        print("미승인 기사이므로 이미지 생성을 생략합니다.")

        return result

    # 7. Illustrator Agent
    print("\n[Illustrator Agent]")

    illustration_result = await illustrator_agent(
        article=critique_result["draft"]
    )

    result["illustrator"] = illustration_result

    print(
        "이미지 생성 상태:",
        illustration_result["status"]
    )

    # 8. Designer Agent
    print("\n[Designer Agent]")

    designer_result = designer_agent(
        article=critique_result["draft"],
        sources=curator_result["sources"],
        illustration=illustration_result
    )

    result["designer"] = designer_result

    print(
        "HTML 생성 완료:",
        designer_result["html_path"]
    )

    return result


# 기존 run_workflow()를 감싸는 Wrapper 함수이다. 
# 각 기사에 고유한 index를 부여한다.
# 기사 생성 성공 여부를 판단하고, 개별 기사 생성 오류를 처리한다
# 다른 기사 생성에 오류가 전파되지 않도록 격리

async def generate_article(
    topic: str,
    index: int
):

    print(f"[Reporter {index + 1}] 시작: {topic}")

    try:

        result = await run_workflow(topic)

        designer = result.get("designer")

        if (
            result["status"] != "approved"
            or not designer
            or designer["status"] != "rendered"
        ):

            print(
                f"[Reporter {index + 1}] 실패: "
                f"{result['status']}"
            )

            return {
                "index": index,
                "topic": topic,
                "status": "failed",
                "reason": result["status"],
                "result": None
            }

        print(
            f"[Reporter {index + 1}] 완료: {topic}"
        )

        return {
            "index": index,
            "topic": topic,
            "status": "success",
            "reason": None,
            "result": result
        }

    except Exception as e:

        print(
            f"[Reporter {index + 1}] 오류: "
            f"{type(e).__name__}: {e}"
        )

        return {
            "index": index,
            "topic": topic,
            "status": "failed",
            "reason": type(e).__name__,
            "result": None
        }

async def generate_articles(
    topics: list[str],
    max_concurrent: int = 2
):

    if max_concurrent < 1:
        raise ValueError(
            "max_concurrent must be at least 1"
        )

    semaphore = asyncio.Semaphore(max_concurrent)

    async def limited_generate(topic, index):

        async with semaphore:

            return await generate_article(
                topic,
                index
            )

    tasks = [
        limited_generate(topic, index)
        for index, topic in enumerate(topics)
    ]

    results = await asyncio.gather(*tasks)

    return sorted(
        results,
        key=lambda result: result["index"]
    )


async def run_newspaper(
    topics: list[str],
    max_concurrent: int = 2
):

    topics = list(dict.fromkeys(
        topic.strip()
        for topic in topics
        if topic.strip()
    ))

    if not topics:
        raise ValueError("At least one topic is required")

    # 전체 신문 생성 결과
    result = {
        "topics": topics,
        "status": "running",
        "article_results": [],
        "successful": [],
        "failed": [],
        "edition": None,
        "publisher": None
    }

    # ===================================
    # 1. Reporter: 기사 병렬 생성
    # ===================================

    print("\n[Reporter] 기사 생성 시작")

    article_results = await generate_articles(
        topics=topics,
        max_concurrent=max_concurrent
    )

    result["article_results"] = article_results

    successful = [
        article
        for article in article_results
        if article["status"] == "success"
    ]

    failed = [
        article
        for article in article_results
        if article["status"] == "failed"
    ]

    result["successful"] = successful
    result["failed"] = failed

    print(f"\n성공한 기사: {len(successful)}개")
    print(f"실패한 기사: {len(failed)}개")

    # 성공한 기사가 없으면 Workflow 종료
    if not successful:

        result["status"] = "no_articles"

        return result

    # ===================================
    # 2. Editor
    # ===================================

    print("\n[Editor] 기사 취합 및 서문 작성")

    edition_articles = prepare_edition_articles(
        successful
    )

    edition = await editor_agent(
        edition_articles
    )

    result["edition"] = edition

    # ===================================
    # 3. Publisher
    # ===================================

    print("\n[Publisher] 신문 발간 시작")

    publish_result = publish_edition(
        edition=edition,
        failed_articles=failed
    )

    result["publisher"] = publish_result
    result["status"] = publish_result["status"]

    print("\n[Publisher] 신문 발간 완료")

    return result