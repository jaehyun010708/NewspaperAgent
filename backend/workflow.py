# LangGraph 기반 Workflow
#
# 1. 기사 그래프   : 주제 1개 -> 기사 1개
# 2. 신문 그래프   : 주제 N개 -> 기사 N개(병렬) -> 편집 -> 발간
#
# 읽는 순서: State(공유 데이터) -> Node(작업) -> Route(분기) -> Graph(연결)
# 기존 while 루프 버전은 workflow_legacy.py 에 있다.

import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from backend.agents.assignment import assignment_agent
from backend.agents.critique import critique_agent
from backend.agents.curator import curator_agent
from backend.agents.designer import designer_agent
from backend.agents.editor import editor_agent, prepare_edition_articles
from backend.agents.illustrator import illustrator_agent
from backend.agents.publisher import publish_edition
from backend.agents.search import merge_results, search_agent, widen
from backend.agents.writer import (
    revise_article,
    validate_citations,
    writer_agent
)
from backend.schemas import ArticleDraft


MAX_SEARCH_RETRIES = 2
MAX_REVISIONS = 2


# =======================================
# 1. 기사 그래프
# =======================================

# State: 모든 노드가 공유하는 데이터.
# 노드가 반환한 key만 갱신되고, 나머지는 그대로 유지된다.
class ArticleState(TypedDict, total=False):

    topic: str
    status: str

    assignment: dict
    search: dict          # 최초 검색 결과
    search_pool: dict     # 재검색 결과까지 병합된 현재 후보
    search_retries: int
    curator: dict

    writer: dict          # 초안과 출처 검증 결과
    draft: ArticleDraft   # 현재 기사 (수정될 때마다 교체)
    review: dict
    revision_count: int

    # Annotated의 두 번째 값이 reducer이다.
    # 덮어쓰지 않고 기존 리스트 뒤에 이어 붙인다.
    history: Annotated[list, operator.add]

    illustrator: dict
    designer: dict


# ----- Node: State를 받아 변경할 값만 반환 -----

async def assign_node(state: ArticleState):

    print("\n[Assignment Agent]")

    assignment = await assignment_agent(query=state["topic"], count=3)

    for query in assignment["queries"]:
        print("-", query)

    return {"assignment": assignment}


async def search_node(state: ArticleState):

    print("\n[Search Agent]")

    result = await search_agent(
        queries=state["assignment"]["queries"],
        time_range="week",
        max_retries=2,
        min_articles=5
    )

    return {"search": result, "search_pool": result, "search_retries": 0}


async def curate_node(state: ArticleState):

    print("\n[Curator Agent]")

    pool = state["search_pool"]
    retries = state["search_retries"]

    curated = await curator_agent(
        query=state["topic"],
        candidates=pool["candidates"],
        images=pool["images"],
        min_sources=3,
        max_sources=5
    )

    print(f"선별된 기사 수: {len(curated['sources'])}개")

    if not curated["retry_search"]:
        status = "success"

    elif pool.get("errors"):
        status = "search_error"

    elif retries >= MAX_SEARCH_RETRIES or widen(pool["time_range"]) is None:
        status = "insufficient_sources"

    else:
        status = "retry_search"

    return {
        "status": status,
        "curator": {
            **curated,
            "time_range": pool["time_range"],
            "curator_retry_count": retries,
            "status": status
        }
    }


async def re_search_node(state: ArticleState):

    pool = state["search_pool"]
    next_range = widen(pool["time_range"])

    print(f"Curator 재검색 요청: {pool['time_range']} -> {next_range}")

    new_result = await search_agent(
        queries=state["assignment"]["queries"],
        time_range=next_range,
        max_retries=0
    )

    # 기존 후보와 신규 후보 병합
    merged = merge_results([
        {"results": result["candidates"], "images": result["images"]}
        for result in (pool, new_result)
    ])

    return {
        "search_pool": {**new_result, **merged},
        "search_retries": state["search_retries"] + 1
    }


async def write_node(state: ArticleState):

    print("\n[Writer Agent]")

    sources = state["curator"]["sources"]

    draft = await writer_agent(
        query=state["topic"],
        sources=sources,
        language="Korean"
    )

    return {
        "draft": draft,
        "revision_count": 0,
        "writer": {
            "draft": draft,
            "validation": validate_citations(draft=draft, sources=sources)
        }
    }


async def critique_node(state: ArticleState):

    count = state["revision_count"]

    print(f"\n[Critique Agent - Round {count + 1}]")

    review = await critique_agent(
        query=state["topic"],
        draft=state["draft"],
        sources=state["curator"]["sources"]
    )

    print("승인 여부:", review["approved"])
    print("평가 방식:", review["review_type"])

    if review["approved"]:
        status = "approved"

    elif count >= MAX_REVISIONS:
        status = "revision_limit_reached"

    else:
        status = "needs_revision"

    return {
        "status": status,
        "review": review,
        # reducer가 있으므로 새 항목만 반환하면 누적된다.
        "history": [{
            "revision_count": count,
            "draft": state["draft"],
            "review": review
        }]
    }


async def revise_node(state: ArticleState):

    count = state["revision_count"] + 1
    feedback = state["review"]["feedback"]

    print(f"\n[Writer Agent - Revision {count}]")
    print("Feedback:", feedback)

    revised = await revise_article(
        query=state["topic"],
        sources=state["curator"]["sources"],
        draft=state["draft"],
        feedback=feedback
    )

    print("수정 사항:", revised.message)

    return {"draft": revised, "revision_count": count}


async def illustrate_node(state: ArticleState):

    print("\n[Illustrator Agent]")

    illustration = await illustrator_agent(article=state["draft"])

    print("이미지 생성 상태:", illustration["status"])

    return {"illustrator": illustration}


def design_node(state: ArticleState):

    print("\n[Designer Agent]")

    designed = designer_agent(
        article=state["draft"],
        sources=state["curator"]["sources"],
        illustration=state["illustrator"]
    )

    print("HTML 생성 완료:", designed["html_path"])

    return {"designer": designed}


# ----- Route: State를 읽고 다음 노드 이름만 반환 (State 수정 불가) -----

def route_after_curate(state: ArticleState):

    if state["status"] == "success":
        return "write"

    if state["status"] == "retry_search":
        return "re_search"

    print("충분한 출처를 확보하지 못했습니다.")
    return END


def route_after_critique(state: ArticleState):

    if state["status"] == "approved":
        return "illustrate"

    if state["status"] == "needs_revision":
        return "revise"

    print("미승인 기사이므로 이미지 생성을 생략합니다.")
    return END


# ----- Graph: 노드 연결 -----
# 노드 이름은 State의 key와 겹치지 않게 동사로 짓는다.

def build_article_graph():

    graph = StateGraph(ArticleState)

    graph.add_node("assign", assign_node)
    graph.add_node("search_news", search_node)
    graph.add_node("curate", curate_node)
    graph.add_node("re_search", re_search_node)
    graph.add_node("write", write_node)
    graph.add_node("critique", critique_node)
    graph.add_node("revise", revise_node)
    graph.add_node("illustrate", illustrate_node)
    graph.add_node("design", design_node)

    graph.add_edge(START, "assign")
    graph.add_edge("assign", "search_news")
    graph.add_edge("search_news", "curate")

    # 반복 1: curate -> re_search -> curate
    graph.add_conditional_edges(
        "curate", route_after_curate, ["write", "re_search", END]
    )
    graph.add_edge("re_search", "curate")

    # 반복 2: critique -> revise -> critique
    graph.add_edge("write", "critique")
    graph.add_conditional_edges(
        "critique", route_after_critique, ["illustrate", "revise", END]
    )
    graph.add_edge("revise", "critique")

    graph.add_edge("illustrate", "design")
    graph.add_edge("design", END)

    return graph.compile()


article_graph = build_article_graph()


# 기사 그래프를 실행하고, 최종 State를 기존 반환 형식으로 변환
async def run_workflow(topic: str):

    if not topic.strip():
        raise ValueError("Topic must not be empty")

    state = await article_graph.ainvoke({"topic": topic})

    critique = None

    if "review" in state:

        critique = {
            "draft": state["draft"],
            "approved": state["review"]["approved"],
            "status": state["status"],
            "revision_count": state["revision_count"],
            "review": state["review"],
            "history": state["history"]
        }

    return {
        "topic": topic,
        "assignment": state["assignment"],
        "search": state["search"],
        "curator": state["curator"],
        "writer": state.get("writer"),
        "critique": critique,
        "illustrator": state.get("illustrator"),
        "designer": state.get("designer"),
        "status": state["status"]
    }


# =======================================
# 2. 신문 그래프
# =======================================

class NewspaperState(TypedDict, total=False):

    topics: list[str]
    status: str

    # 병렬 노드들이 동시에 쓰는 key이므로 reducer가 반드시 필요하다.
    article_results: Annotated[list, operator.add]

    successful: list[dict]
    failed: list[dict]
    edition: dict | None
    publisher: dict | None


# Send로 전달받는 입력. 신문 State 전체가 아니라 이 값만 받는다.
class ArticleTask(TypedDict):

    topic: str
    index: int


# 주제마다 generate_article 노드를 하나씩 병렬 실행
def dispatch_topics(state: NewspaperState):

    print("\n[Reporter] 기사 생성 시작")

    return [
        Send("generate_article", {"topic": topic, "index": index})
        for index, topic in enumerate(state["topics"])
    ]


# 병렬 노드 하나의 예외가 그래프 전체를 중단시키지 않도록
# 여기서 예외를 잡아 실패 결과로 바꾼다.
async def generate_article_node(task: ArticleTask):

    topic = task["topic"]
    label = f"[Reporter {task['index'] + 1}]"

    print(f"{label} 시작: {topic}")

    result = None

    try:

        result = await run_workflow(topic)

        designer = result["designer"]

        if (
            result["status"] == "approved"
            and designer
            and designer["status"] == "rendered"
        ):
            reason = None
            print(f"{label} 완료: {topic}")

        else:
            reason = result["status"]
            print(f"{label} 실패: {reason}")

    except Exception as e:

        reason = type(e).__name__
        print(f"{label} 오류: {reason}: {e}")

    return {
        "article_results": [{
            "index": task["index"],
            "topic": topic,
            "status": "failed" if reason else "success",
            "reason": reason,
            "result": None if reason else result
        }]
    }


# 모든 병렬 노드가 끝난 뒤 한 번만 실행된다.
def collect_node(state: NewspaperState):

    results = sorted(state["article_results"], key=lambda r: r["index"])

    successful = [r for r in results if r["status"] == "success"]
    failed = [r for r in results if r["status"] == "failed"]

    print(f"\n성공한 기사: {len(successful)}개")
    print(f"실패한 기사: {len(failed)}개")

    return {
        "successful": successful,
        "failed": failed,
        "status": "running" if successful else "no_articles"
    }


def route_after_collect(state: NewspaperState):

    return "edit" if state["successful"] else END


async def edit_node(state: NewspaperState):

    print("\n[Editor] 기사 취합 및 서문 작성")

    articles = prepare_edition_articles(state["successful"])

    return {"edition": await editor_agent(articles)}


def publish_node(state: NewspaperState):

    print("\n[Publisher] 신문 발간 시작")

    published = publish_edition(
        edition=state["edition"],
        failed_articles=state["failed"]
    )

    print("\n[Publisher] 신문 발간 완료")

    return {"publisher": published, "status": published["status"]}


def build_newspaper_graph():

    graph = StateGraph(NewspaperState)

    graph.add_node("generate_article", generate_article_node)
    graph.add_node("collect", collect_node)
    graph.add_node("edit", edit_node)
    graph.add_node("publish", publish_node)

    graph.add_conditional_edges(START, dispatch_topics, ["generate_article"])
    graph.add_edge("generate_article", "collect")
    graph.add_conditional_edges("collect", route_after_collect, ["edit", END])
    graph.add_edge("edit", "publish")
    graph.add_edge("publish", END)

    return graph.compile()


newspaper_graph = build_newspaper_graph()


async def run_newspaper(
    topics: list[str],
    max_concurrent: int = 2,
    on_progress=None
):

    if max_concurrent < 1:
        raise ValueError("max_concurrent must be at least 1")

    # 공백 제거 및 중복 주제 제거
    topics = list(dict.fromkeys(
        topic.strip()
        for topic in topics
        if topic.strip()
    ))

    if not topics:
        raise ValueError("At least one topic is required")

    final_state = {}

    # ainvoke는 마지막 결과만 주지만, astream은 중간 과정도 준다.
    # updates: 방금 끝난 노드의 반환값 / values: 그 시점의 전체 State
    async for mode, chunk in newspaper_graph.astream(
        {
            "topics": topics,
            "status": "running",
            "edition": None,
            "publisher": None
        },
        # 동시에 실행할 노드 수 제한 (기존 Semaphore 역할)
        config={"max_concurrency": max_concurrent},
        stream_mode=["updates", "values"]
    ):

        if mode == "values":
            final_state = chunk

        elif on_progress:

            for node, update in chunk.items():
                on_progress(node, update)

    return final_state
