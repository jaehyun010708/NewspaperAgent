import os
import re
import math

from pathlib import Path
from datetime import datetime
from urllib.parse import urlsplit

from jinja2 import (
    Environment,
    FileSystemLoader,
    select_autoescape
)

from markupsafe import Markup, escape

from backend.config import PROJECT_ROOT
from backend.schemas import ArticleDraft

TEMPLATE_DIR = PROJECT_ROOT / "backend" / "templates"

env = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    autoescape=select_autoescape(["html", "xml"])
)

def calculate_reading_time(
    article: ArticleDraft,
    words_per_minute: int = 230
):

    if words_per_minute <= 0:
        raise ValueError("words_per_minute must be positive")

    text = " ".join(article.paragraphs)

    text = re.sub(r"\[\d+\]", "", text)

    word_count = len(text.split())

    reading_time = math.ceil(
        word_count / words_per_minute
    )

    return max(1, reading_time)

def format_citations(
    text: str,
    source_count: int
):

    parts = re.split(r"(\[\d+\])", text)

    result = []

    for part in parts:

        match = re.fullmatch(r"\[(\d+)\]", part)

        if match:

            number = int(match.group(1))

            if 1 <= number <= source_count:

                result.append(
                    Markup(
                        '<a class="citation" '
                        'href="#source-{}">[{}]</a>'
                    ).format(number, number)
                )

                continue

        result.append(escape(part))

    return Markup("").join(result)

def prepare_article_data(
    article: ArticleDraft,
    sources: list[dict],
    illustration: dict,
    output_dir: Path
):

    # 1. 이미지 경로 처리
    image_url = None

    image_path = illustration.get("image_path")

    if (
        illustration.get("status") == "generated"
        and image_path
        and Path(image_path).is_file()
    ):

        image_url = Path(
            os.path.relpath(image_path, output_dir)
        ).as_posix()

    # 2. 출처 데이터 처리
    references = []

    for i, source in enumerate(sources, start=1):

        url = source.get("url") or ""

        try:

            parsed = urlsplit(url)

            if (
                parsed.scheme not in ("http", "https")
                or not parsed.netloc
            ):
                url = ""

        except ValueError:

            url = ""

        references.append({
            "number": i,
            "title": source.get("title") or "Untitled",
            "url": url
        })

    # 3. Template 입력 데이터 구성
    return {
        "title": article.title,

        "summary": format_citations(
            article.summary,
            len(sources)
        ),

        "paragraphs": [
            format_citations(p, len(sources))
            for p in article.paragraphs
        ],

        "highlight": format_citations(
            article.highlight,
            len(sources)
        ),

        "image_url": image_url,

        "sources": references,

        "reading_time": calculate_reading_time(article),

        "published_date": datetime.now().strftime("%Y.%m.%d")
    }

def designer_agent(
    article: ArticleDraft,
    sources: list[dict],
    illustration: dict
):

    # 1. HTML 저장 경로 설정
    output_dir = PROJECT_ROOT / "outputs"

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    # 2. Template 입력 데이터 구성
    article_data = prepare_article_data(
        article=article,
        sources=sources,
        illustration=illustration,
        output_dir=output_dir
    )

    # 3. HTML Template 불러오기
    template = env.get_template("article.html")

    # 4. HTML 렌더링
    html = template.render(**article_data)

    # 5. 파일명 생성
    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    html_path = output_dir / f"article_{timestamp}.html"

    # 6. HTML 파일 저장
    html_path.write_text(
        html,
        encoding="utf-8"
    )

    return {
        "status": "rendered",
        "html_path": str(html_path),
        "reading_time": article_data["reading_time"],
        "has_image": article_data["image_url"] is not None
    }