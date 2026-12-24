# 발간된 신문 폴더(첫 면 + 기사 + 이미지)를 HTML 파일 하나로 합친다.
# 이미 발간된 폴더를 읽기만 하므로 원본 파일은 바뀌지 않는다.

import base64
import mimetypes
import re
from pathlib import Path


PAGE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
body {{
    margin: 0;
    background: #efeee8;
    color: #262920;
    font-family: Georgia, "Noto Serif KR", serif;
}}
.back {{ display: block; padding: 20px; text-align: center; color: #52734c; }}
@media print {{
    body {{ background: white; }}
    .back {{ display: none; }}
    .page {{ break-before: page; }}
}}
{styles}
</style>
</head>
<body>
{sections}
<script>
// 첫 면의 이미지를 기사 본문에서 재사용한다. (파일 크기 절약)
for (const img of document.querySelectorAll("img[data-image]")) {{
    img.src = document.getElementById(img.dataset.image).src;
}}
</script>
</body>
</html>
"""


def split_page(path: Path):

    html = path.read_text(encoding="utf-8")

    def inner(tag):
        return re.search(rf"<{tag}>(.*?)</{tag}>", html, re.DOTALL).group(1)

    return inner("title"), inner("style"), inner("body")


def build_single_file(edition_dir: Path):

    title, css, front = split_page(edition_dir / "newspaper.html")

    # 두 템플릿의 CSS가 섞이지 않도록 각 영역 안에서만 적용한다. (CSS nesting)
    styles = [f"#front {{ {css} }}"]
    articles = []
    image_ids = {}

    # 1. 첫 면: 이미지를 파일 안에 직접 넣는다.
    def embed_image(match):

        path = edition_dir / match.group(1)
        image_id = image_ids[path.name] = f"image-{len(image_ids) + 1}"

        mime = mimetypes.guess_type(path.name)[0] or "image/png"
        data = base64.b64encode(path.read_bytes()).decode()

        return f'id="{image_id}" src="data:{mime};base64,{data}"'

    front = re.sub(r'src="([^"]+)"', embed_image, front)

    # 2. 기사: 본문을 이어 붙이고, 파일 링크를 페이지 안 링크로 바꾼다.
    paths = sorted((edition_dir / "articles").glob("article_*.html"))

    for number, path in enumerate(paths, start=1):

        _, css, body = split_page(path)

        if number == 1:
            styles.append(f".page {{ {css} }}")

        # 출처 번호(source-1)는 기사마다 겹치므로 기사 번호를 붙인다.
        body = body.replace('id="source-', f'id="article-{number}-source-')
        body = body.replace('href="#source-', f'href="#article-{number}-source-')

        body = re.sub(
            r'src="([^"]+)"',
            lambda m: f'data-image="{image_ids[Path(m.group(1)).name]}"',
            body
        )

        front = front.replace(
            f'href="articles/{path.name}"',
            f'href="#article-{number}"'
        )

        articles.append(
            f'<section class="page" id="article-{number}">{body}'
            '<a class="back" href="#front">↑ 첫 면으로</a></section>'
        )

    return PAGE.format(
        title=title,
        styles="\n".join(styles),
        sections="\n".join([f'<div id="front">{front}</div>', *articles])
    )
