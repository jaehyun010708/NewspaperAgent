# NewspaperAgent

관심 있는 주제를 입력하면 AI 에이전트가 뉴스를 검색하고 기사를 작성해 HTML 신문으로 발간합니다. LangGraph로 만들었습니다.

## 흐름

- **기사 (주제마다 병렬 실행):** 검색어 생성 → 검색 → 출처 선별 → 작성 → 검수 → 삽화 → 디자인
- **신문:** 기사 취합 → 서문 작성 → 발간

출처가 부족하면 기간을 넓혀 다시 검색하고, 검수에서 반려되면 기사를 수정합니다. 그래프는 `backend/workflow.py`에 있습니다.

## 실행

OpenAI와 Tavily API 키가 필요하며, 신문을 만들 때마다 API 비용이 발생합니다.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # API 키 입력
.venv/bin/python web.py
```

http://127.0.0.1:8000 에서 주제를 입력하세요. 터미널에서만 쓰려면 `python main.py`를 실행합니다.

결과는 `outputs/`에 저장됩니다. 웹 서버에는 로그인 기능이 없으므로 인터넷에 그대로 공개하지 마세요.
