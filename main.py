import asyncio

from backend.workflow import run_newspaper


async def main():

    print("=" * 60)
    print("               AI NEWSPAPER")
    print("=" * 60)

    # 관심 주제 입력
    user_input = input(
        "관심 있는 뉴스 주제를 입력하세요 (쉼표로 구분): "
    )

    topics = [
        topic.strip()
        for topic in user_input.split(",")
        if topic.strip()
    ]

    if not topics:
        print("최소 하나의 주제를 입력해주세요.")
        return

    print("\n[입력된 뉴스 주제]")

    for i, topic in enumerate(topics, start=1):
        print(f"{i}. {topic}")

    # Newspaper Workflow 실행
    try:

        result = await run_newspaper(
            topics=topics,
            max_concurrent=2
        )

    except Exception as e:

        print(
            f"\n신문 생성 오류: "
            f"{type(e).__name__}: {e}"
        )

        return

    # ===================================
    # 실행 결과 출력
    # ===================================

    print("\n" + "=" * 60)
    print("                 발간 결과")
    print("=" * 60)

    print(f"Status: {result['status']}")
    print(f"성공: {len(result['successful'])}개")
    print(f"실패: {len(result['failed'])}개")

    # 생성된 기사 출력
    print("\n[완성된 기사]")

    for i, article in enumerate(
        result["successful"],
        start=1
    ):

        draft = article["result"]["critique"]["draft"]

        print(f"{i}. {draft.title}")

    # 실패한 기사 출력
    if result["failed"]:

        print("\n[생성에 실패한 기사]")

        for article in result["failed"]:

            print(
                f"- {article['topic']}: "
                f"{article['reason']}"
            )

    # 최종 발간 결과 출력
    if result["status"] == "published":

        publisher = result["publisher"]

        print("\n[Edition ID]")
        print(publisher["edition_id"])

        print("\n[Editor's Note]")
        print(result["edition"]["editor_note"])

        print("\n[Newspaper HTML]")
        print(publisher["html_path"])

        print("\n[Edition Metadata]")
        print(publisher["json_path"])

        print("\n신문 발간이 완료되었습니다!")

    else:

        print("\n발간 가능한 기사가 없습니다.")


if __name__ == "__main__":

    asyncio.run(main())