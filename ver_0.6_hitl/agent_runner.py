"""대화형 승인 입력을 HITL 에이전트 실행에 연결합니다."""

from agent_hitl import run_with_approval


def request_approval(decision):
    """예약 정보를 보여주고 사용자의 승인 여부를 반환합니다."""
    args = decision["arguments"]
    print(f"출장일 {args['trip_date']} | 미팅 {args['meeting_time']} | 교통편 {args['transport_type']}")
    print(decision["reason"])
    while True:
        choice = input("실습용 교통편 예약을 승인하시겠습니까? [y/n] ").strip().lower()
        if choice in ("y", "n"):
            return choice == "y"
        print("y 또는 n을 입력해 주세요.")


def run(goal, max_steps=5):
    """사용자 목표를 받아 승인과 재개를 포함한 실행 결과를 반환합니다."""
    return run_with_approval(goal, request_approval, max_steps=max_steps)
