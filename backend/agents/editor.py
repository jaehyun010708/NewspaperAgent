from datetime import date

from backend.llm import get_llm
from backend.schemas import EditorNote
from backend.prompts import EDITOR_PROMPT


def prepare_edition_articles(successful: list[dict]):

    articles = []

    for item in successful:

        result = item["result"]

        draft = result["critique"]["draft"]
        designer = result["designer"]
        illustration = result.get("illustrator") or {}

        articles.append({
            "index": item["index"],
            "topic": item["topic"],
            "title": draft.title,
            "summary": draft.summary,
            "highlight": draft.highlight,
            "html_path": designer["html_path"],

            "image_path": (
                illustration.get("image_path")
                if designer["has_image"]
                else None
            ),

            "reading_time": designer["reading_time"],

            "sources": [
                {
                    "title": source.get("title"),
                    "url": source.get("url")
                }
                for source in result["curator"]["sources"]
            ]
        })

    return articles


def format_edition_articles(articles: list[dict]):

    formatted = []

    for i, article in enumerate(articles, start=1):

        text = f"""
[Article {i}]
Topic: {article["topic"]}
Title: {article["title"]}
Summary: {article["summary"]}
"""

        formatted.append(text)

    return "\n".join(formatted)


async def editor_agent(
    articles: list[dict],
    language: str = "Korean"
):

    if not articles:
        raise ValueError("No completed articles to edit")

    today = date.today().isoformat()

    articles_text = format_edition_articles(articles)

    llm = get_llm()

    chain = (
        EDITOR_PROMPT
        | llm.with_structured_output(EditorNote)
    )

    result = await chain.ainvoke({
        "today": today,
        "articles": articles_text,
        "language": language
    })

    return {
        "date": today,
        "editor_note": result.note,
        "articles": articles,
        "article_count": len(articles)
    }