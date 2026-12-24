# 모든 Agent들의 LLM 출력 구조 관리
# 즉, LLM에게 넘겨주기 위한 Structured Output 관리

from pydantic import BaseModel, Field

# For Assignment Agent
class SearchPlan(BaseModel):
    queries: list[str] = Field(
        description="Specific and distinct news search queries"
    )

# For Curator Agent
class CuratedSources(BaseModel):

    urls: list[str] = Field(
        description=(
            "URLs of the most relevant and credible "
            "articles selected from the provided candidates"
        )
    )

    image_url: str = Field(
        description=(
            "URL of the most relevant image from the "
            "provided image candidates. "
            "Return an empty string if no suitable image exists."
        )
    )

# Writer Agent

class ArticleDraft(BaseModel):

    title: str = Field(
        description="The headline of the newspaper article"
    )

    summary: str = Field(
        description="A concise summary of the article"
    )

    paragraphs: list[str] = Field(
        description=(
            "The main article body, divided into paragraphs "
            "with inline source citations such as [1] and [2]"
        )
    )

    highlight: str = Field(
        description="The most important takeaway from the article"
    )


class ArticleRevision(ArticleDraft):

    message: str = Field(
        description=(
            "A concise explanation of the changes made "
            "in response to the revision feedback"
        )
    )

class CritiqueResult(BaseModel):

    approved: bool = Field(
        description="Whether the article is approved"
    )

    feedback: str = Field(
        description=(
            "Specific and actionable feedback for revision. "
            "Return an empty string if approved."
        )
    )

# Illustrator Agent

class ArtBrief(BaseModel):

    brief: str = Field(
        description=(
            "A concrete visual concept for a newspaper "
            "editorial illustration based on the article"
        )
    )

# Publisher & Editor Agent

class EditorNote(BaseModel):
    note: str = Field(
        description="A concise editorial introduction to the newspaper edition"
    )