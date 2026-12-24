# 웹 서버: 주제를 입력받아 신문을 생성하고 링크와 다운로드 파일을 제공한다.
#
# 실행: .venv/bin/python web.py  ->  http://127.0.0.1:8000

import asyncio
import re
import uuid

import uvicorn
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.config import PROJECT_ROOT
from backend.single_file import build_single_file
from backend.workflow import run_newspaper


OUTPUT_DIR = PROJECT_ROOT / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

INDEX_HTML = PROJECT_ROOT / "backend" / "templates" / "index.html"

# API 비용이 과도하게 나가지 않도록 제한
MAX_TOPICS = 6
MAX_TOPIC_LENGTH = 100

app = FastAPI(title="AI Newspaper")

# 작업 상태. 메모리에만 있으므로 서버를 재시작하면 사라진다.
# (완성된 신문 파일은 outputs/ 에 남는다.)
jobs: dict[str, dict] = {}
running_tasks: set[asyncio.Task] = set()


class NewspaperRequest(BaseModel):

    topics: list[str]


async def run_job(job: dict):

    def on_progress(node, update):

        if node == "generate_article":

            for article in update["article_results"]:

                job["articles"][article["index"]].update(
                    status=article["status"],
                    reason=article["reason"]
                )

        elif node == "collect" and update["successful"]:
            job["stage"] = "editing"

        elif node == "edit":
            job["stage"] = "publishing"

    try:

        result = await run_newspaper(
            job["topics"],
            max_concurrent=2,
            on_progress=on_progress
        )

        if result["status"] == "published":

            edition_id = result["publisher"]["edition_id"]

            job["url"] = f"/outputs/{edition_id}/newspaper.html"
            job["download_url"] = f"/api/editions/{edition_id}/download"

        job["status"] = result["status"]

    except Exception as e:

        print(f"신문 생성 오류: {type(e).__name__}: {e}")

        job["status"] = "error"
        job["error"] = type(e).__name__


@app.get("/")
def index():

    return FileResponse(INDEX_HTML)


# 생성에는 몇 분이 걸리므로, 작업만 등록하고 바로 응답한다.
@app.post("/api/newspapers", status_code=202)
async def create_newspaper(request: NewspaperRequest):

    topics = list(dict.fromkeys(
        topic.strip() for topic in request.topics if topic.strip()
    ))

    if not topics:
        raise HTTPException(400, "주제를 하나 이상 입력해주세요.")

    if len(topics) > MAX_TOPICS:
        raise HTTPException(400, f"주제는 최대 {MAX_TOPICS}개까지 가능합니다.")

    if any(len(topic) > MAX_TOPIC_LENGTH for topic in topics):
        raise HTTPException(400, f"주제는 {MAX_TOPIC_LENGTH}자 이내로 입력해주세요.")

    if any(job["status"] == "running" for job in jobs.values()):
        raise HTTPException(409, "이미 신문을 만들고 있습니다. 끝난 뒤 다시 시도해주세요.")

    job = {
        "id": uuid.uuid4().hex,
        "status": "running",
        "stage": "writing",
        "topics": topics,
        "articles": [
            {"topic": topic, "status": "running", "reason": None}
            for topic in topics
        ],
        "url": None,
        "download_url": None,
        "error": None
    }

    jobs[job["id"]] = job

    # 참조를 보관하지 않으면 실행 중에 task가 사라질 수 있다.
    task = asyncio.create_task(run_job(job))
    running_tasks.add(task)
    task.add_done_callback(running_tasks.discard)

    return job


@app.get("/api/newspapers/{job_id}")
async def get_newspaper(job_id: str):

    if job_id not in jobs:
        raise HTTPException(404, "작업을 찾을 수 없습니다.")

    return jobs[job_id]


# 첫 면, 기사, 이미지를 HTML 파일 하나로 합쳐서 내려준다.
@app.get("/api/editions/{edition_id}/download")
def download_edition(edition_id: str):

    edition_dir = OUTPUT_DIR / edition_id

    if (
        not re.fullmatch(r"edition_[0-9_]+", edition_id)
        or not edition_dir.is_dir()
    ):
        raise HTTPException(404, "신문을 찾을 수 없습니다.")

    return Response(
        build_single_file(edition_dir),
        media_type="text/html",
        headers={
            "Content-Disposition": f'attachment; filename="{edition_id}.html"'
        }
    )


app.mount("/outputs", StaticFiles(directory=OUTPUT_DIR), name="outputs")


if __name__ == "__main__":

    # 127.0.0.1: 이 컴퓨터에서만 접속 가능
    uvicorn.run(app, host="127.0.0.1", port=8000)
