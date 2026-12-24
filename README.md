# 📰 AI Newspaper Agent

사용자의 관심 주제를 기반으로 정보 검색부터 기사 작성, 검토, 이미지 생성, 신문 발간까지 자동화하는 Multi-Agent 시스템입니다.

[GPT Newspaper](https://github.com/rotemweiss57/gpt-newspaper)를 참고했습니다.

## Workflow

```mermaid
graph TD
    A[User Input] --> B[Assignment]
    B --> C[Search]
    C --> D[Curator]
    D -->|Insufficient Sources| C
    D -->|Search Limit Reached| X[Failed]
    D -->|Valid Sources| E[Writer]
    E --> F[Critique]
    F -->|Revision Required| G[Revision]
    G --> F
    F -->|Approved| H[Illustrator]
    F -->|Revision Limit Reached| X
    H --> I[Designer]
    I --> J[Editor]
    J --> K[Publisher]
    K --> L[Newspaper]
```

## Agent Architecture

| Agent | Description |
|---|---|
| Assignment | 사용자 관심 주제 분석 및 검색어 생성 |
| Search | Tavily 기반 뉴스 및 이미지 검색 |
| Curator | 관련성 높은 출처 선별 및 URL 검증 |
| Writer | 수집된 출처를 기반으로 기사 작성 |
| Critique | 기사 품질 및 출처 검토, 수정 피드백 생성 |
| Illustrator | 기사 내용에 적합한 AI 이미지 생성 |
| Designer | 개별 기사 HTML 렌더링 |
| Editor | 완성된 기사 취합 및 편집자 서문 작성 |
| Publisher | 최종 신문 HTML 생성 및 발간 |

## Key Features

- 여러 검색어를 활용한 비동기 검색 및 중복 제거
- 검색 결과 부족 시 검색 기간 확장 및 재검색
- Structured Output 기반 Agent 간 데이터 전달
- 기사 내 출처 번호 검증 및 자동 수정 반복
- 이미지 생성 실패 시 이미지 없이 기사 발간
- LangGraph `StateGraph` 기반 상태 관리, 조건 분기 및 반복 처리
- LangGraph `Send`와 `max_concurrency` 기반 병렬 기사 생성
- 개별 기사 생성 실패에 대한 예외 처리
- Jinja2 기반 HTML 신문 생성
- 웹 화면에서 주제 입력, 진행 상황 확인 및 신문 열람
- 첫 면, 기사, 이미지를 합친 단일 HTML 파일 다운로드

## Tech Stack

- **Language:** Python
- **LLM Framework:** LangChain, LangGraph
- **LLM & Image Generation:** OpenAI API
- **Web Search:** Tavily API
- **Data Validation:** Pydantic
- **Asynchronous Processing:** asyncio
- **Web Server:** FastAPI, Uvicorn
- **HTML Rendering:** Jinja2
- **Development Environment:** WSL2, VS Code, Jupyter Notebook

## Project Structure

```text
NewspaperAgent/
├── backend/
│   ├── agents/
│   │   ├── assignment.py
│   │   ├── search.py
│   │   ├── curator.py
│   │   ├── writer.py
│   │   ├── critique.py
│   │   ├── illustrator.py
│   │   ├── designer.py
│   │   ├── editor.py
│   │   └── publisher.py
│   ├── templates/
│   ├── config.py
│   ├── llm.py
│   ├── prompts.py
│   ├── schemas.py
│   ├── single_file.py
│   └── workflow.py
├── .env.example
├── main.py
├── requirements.txt
└── web.py
```

## Getting Started

### 1. Environment Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. API Keys

`.env.example`을 복사해 프로젝트 루트에 `.env` 파일을 생성하고 API 키를 입력합니다.

```bash
cp .env.example .env
```

```env
OPENAI_API_KEY=your_openai_api_key
TAVILY_API_KEY=your_tavily_api_key
```

### 3. Run

**웹**

```bash
python web.py
```

브라우저에서 http://127.0.0.1:8000 에 접속합니다. 로그인 기능이 없으므로 로컬 환경에서만 사용하는 것을 권장합니다.

**터미널**

```bash
python main.py
```

관심 있는 뉴스 주제를 쉼표로 구분하여 입력합니다. 웹에서는 한 번에 최대 6개까지 입력할 수 있습니다.

```text
AI 기술 동향, 반도체 산업 동향, FC 바르셀로나 최신 소식
```

생성된 신문과 개별 기사는 `outputs/` 디렉토리에 저장됩니다.

## Future Improvements

- 사용자 관심 주제에 따른 동적 검색 전략 수립
- 학술 논문 및 공식 기술 문서 검색을 위한 Multi-Tool Search
- 기사 품질에 대한 정량적 평가
- API 비용 및 실행 시간 모니터링
- Human-in-the-Loop 기반 편집자 승인 시스템

## Reference

- [GPT Newspaper](https://github.com/rotemweiss57/gpt-newspaper)