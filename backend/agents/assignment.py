from datetime import date

from backend.llm import get_llm
from backend.schemas import SearchPlan
from backend.prompts import ASSIGNMENT_PROMPT


async def assignment_agent(query: str, count: int = 2):

    if count <= 1:
        return {"queries": [query]}

    llm = get_llm()

    structured_llm = llm.with_structured_output(SearchPlan)

    chain = ASSIGNMENT_PROMPT | structured_llm

    result = await chain.ainvoke({
        "today": date.today().isoformat(),
        "query": query,
        "count": count
    })

    queries = []
    seen = set()

    for q in result.queries:
        q = q.strip()

        if q and q.lower() not in seen:
            queries.append(q)
            seen.add(q.lower())

    queries = queries[:count] or [query]

    return {"queries": queries}