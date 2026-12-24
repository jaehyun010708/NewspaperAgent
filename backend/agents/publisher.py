import re
import json
import shutil
import tempfile

from pathlib import Path
from datetime import datetime

from jinja2 import (
    Environment,
    FileSystemLoader,
    select_autoescape
)

from backend.config import PROJECT_ROOT


TEMPLATE_DIR = PROJECT_ROOT / "backend" / "templates"

env = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    autoescape=select_autoescape(["html", "xml"])
)


def package_articles(
    articles: list[dict],
    edition_dir: Path
):

    article_dir = edition_dir / "articles"
    image_dir = article_dir / "images"

    article_dir.mkdir(parents=True, exist_ok=True)
    image_dir.mkdir(parents=True, exist_ok=True)

    packaged_articles = []

    for i, article in enumerate(articles, start=1):

        # 기존 기사의 HTML 파일 복사
        original_html = Path(article["html_path"])

        html_filename = f"article_{i:02d}.html"
        new_html_path = article_dir / html_filename

        shutil.copy2(
            original_html,
            new_html_path
        )

        # 이미지가 존재하는 경우에만 복사
        relative_image_path = None

        if article.get("image_path"):

            original_image = Path(article["image_path"])

            new_image_path = (
                image_dir / original_image.name
            )

            shutil.copy2(
                original_image,
                new_image_path
            )

            relative_image_path = (
                new_image_path
                .relative_to(edition_dir)
                .as_posix()
            )

        # 신문 발간에 필요한 정보 구성
        packaged_articles.append({
            "index": article["index"],
            "topic": article["topic"],
            "title": article["title"],

            "summary": re.sub(
                r"\s*\[\d+\]",
                "",
                article["summary"]
            ),

            "highlight": article["highlight"],

            "article_path": (
                new_html_path
                .relative_to(edition_dir)
                .as_posix()
            ),

            "image_path": relative_image_path,
            "reading_time": article["reading_time"],
            "sources": article["sources"]
        })

    return packaged_articles


def render_newspaper(
    edition: dict,
    articles: list[dict]
):

    template = env.get_template("newspaper.html")

    return template.render(
        date=edition["date"],
        editor_note=edition["editor_note"],
        articles=articles,
        article_count=len(articles)
    )


def publish_edition(
    edition: dict,
    failed_articles: list[dict] | None = None
):

    if not edition["articles"]:
        raise ValueError("No completed articles to publish")

    if failed_articles is None:
        failed_articles = []

    output_root = PROJECT_ROOT / "outputs"

    output_root.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    edition_id = f"edition_{timestamp}"

    edition_dir = output_root / edition_id

    # 임시 디렉토리에서 발간 작업
    with tempfile.TemporaryDirectory(
        dir=output_root
    ) as temp_dir:

        staging_dir = Path(temp_dir) / edition_id
        staging_dir.mkdir()

        # 1. 기사 및 이미지 패키징
        packaged_articles = package_articles(
            edition["articles"],
            staging_dir
        )

        # 2. 신문 HTML 생성
        newspaper_html = render_newspaper(
            edition,
            packaged_articles
        )

        html_path = staging_dir / "newspaper.html"

        html_path.write_text(
            newspaper_html,
            encoding="utf-8"
        )

        # 3. 신문 메타데이터 생성
        edition_data = {
            "edition_id": edition_id,
            "date": edition["date"],
            "editor_note": edition["editor_note"],
            "article_count": len(packaged_articles),
            "failed_count": len(failed_articles),
            "articles": packaged_articles,

            "failed_articles": [
                {
                    "topic": article["topic"],
                    "reason": article["reason"]
                }
                for article in failed_articles
            ]
        }

        json_path = staging_dir / "edition.json"

        json_path.write_text(
            json.dumps(
                edition_data,
                ensure_ascii=False,
                indent=2
            ),
            encoding="utf-8"
        )

        # 4. 모든 작업이 성공하면 최종 발간
        staging_dir.rename(edition_dir)

    return {
        "status": "published",
        "edition_id": edition_id,
        "edition_dir": str(edition_dir),
        "html_path": str(
            edition_dir / "newspaper.html"
        ),
        "json_path": str(
            edition_dir / "edition.json"
        ),
        "article_count": len(packaged_articles),
        "failed_count": len(failed_articles)
    }