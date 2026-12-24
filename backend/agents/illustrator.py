import os
import base64

from datetime import datetime

from openai import AsyncOpenAI

from backend.config import PROJECT_ROOT, load_env
from backend.llm import get_llm
from backend.schemas import ArtBrief, ArticleDraft
from backend.prompts import ART_PROMPT


load_env()


IMAGE_MODEL = os.getenv(
    "IMAGE_MODEL",
    "gpt-image-2.5-flare"
).removeprefix("openai:")

IMAGE_QUALITY = os.getenv(
    "IMAGE_QUALITY",
    "medium"
)

IMAGE_STYLE = os.getenv(
    "IMAGE_STYLE",
    "ink"
)

IMAGE_STYLES = {

    "ink": (
        "Black ink editorial illustration, "
        "expressive pen strokes, clean composition, "
        "warm ivory paper background."
    ),

    "engraving": (
        "Vintage newspaper engraving, "
        "fine cross-hatching, detailed linework, "
        "black and white print illustration."
    ),

    "risograph": (
        "Editorial risograph illustration, "
        "limited color palette, grainy print texture, "
        "bold geometric shapes."
    )
}

async def create_art_brief(article: ArticleDraft):

    llm = get_llm()

    chain = (
        ART_PROMPT
        | llm.with_structured_output(ArtBrief)
    )

    brief = await chain.ainvoke({
        "title": article.title,
        "summary": article.summary,
        "highlight": article.highlight
    })

    return brief.brief

def build_image_prompt(
    brief: str,
    style: str = IMAGE_STYLE
):

    if style not in IMAGE_STYLES:
        raise ValueError("Invalid image style")

    style_description = IMAGE_STYLES[style]

    return f"""
Create a professional newspaper editorial illustration.

Visual concept:
{brief}

Visual style:
{style_description}

Composition:
Landscape orientation.
Clear focal point.
Balanced composition.
Suitable for a newspaper article header.

Restrictions:
No words, typography, logos, or watermarks.
Do not imitate documentary news photography.
"""

async def generate_image(
    prompt: str,
    model: str = IMAGE_MODEL,
    quality: str = IMAGE_QUALITY,
    size: str = "1536x1024"
):

    # 1. OpenAI Image API 호출
    async with AsyncOpenAI() as client:

        response = await client.images.generate(
            model=model,
            prompt=prompt,
            size=size,
            quality=quality,
            output_format="png",
            n=1
        )

    # 2. 응답 검증
    if not response.data:
        raise RuntimeError("No image returned")

    image_base64 = response.data[0].b64_json

    if not image_base64:
        raise RuntimeError("Missing image data")

    # 3. Base64 디코딩
    image_bytes = base64.b64decode(image_base64)

    # 4. 저장 경로 설정
    output_dir = PROJECT_ROOT / "outputs" / "images"

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    image_path = output_dir / f"illustration_{timestamp}.png"

    # 5. 이미지 저장
    image_path.write_bytes(image_bytes)

    return image_path

async def illustrator_agent(
    article: ArticleDraft,
    style: str = IMAGE_STYLE
):

    try:

        # Art Brief 생성
        brief = await create_art_brief(article)

        # 이미지 생성 Prompt 구성
        prompt = build_image_prompt(
            brief=brief,
            style=style
        )

        # 이미지 생성
        image_path = await generate_image(prompt)

        return {
            "status": "generated",
            "image_path": str(image_path),
            "image_type": "ai_generated",
            "error": None
        }

    except Exception as e:

        print(f"Illustrator 실패: {type(e).__name__}")
        print("이미지 없이 기사를 생성합니다.")

        return {
            "status": "no_image",
            "image_path": None,
            "image_type": None,
            "error": type(e).__name__
        }