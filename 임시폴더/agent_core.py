"""
파일: agent_core.py
역할: LLM 판단 요청, 선택한 도구 실행 및 상태·이력 갱신

주요 함수:
    ask_llm(): 현재 상태와 실행 이력을 전달하여 다음 행동 선택
    execute_action(): 선택한 도구 실행 후 상태와 이력 갱신
"""

import json
import os
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

from agent_tools import check_calendar, search_transport

MODULE_DIR = Path.cwd().resolve()

for directory in (MODULE_DIR, *MODULE_DIR.parents):
    env_path = directory / ".env"
    if env_path.is_file():
        load_dotenv(env_path)
        break    
    
# OpenAI API 클라이언트 생성
client = OpenAI()

# 실제 구현된 도구만 허용합니다.
SUPPORTED_ACTIONS = (
    "check_calendar",
    "search_transport",
)

# LLM에게 전달하는 판단 지침입니다.
# 하네스 전체가 아니라, 하네스가 사용하는 구성 요소 중 하나입니다.
DECISION_INSTRUCTIONS = """
당신은 부산 출장 준비를 돕는 AI Agent의 판단 역할입니다.
사용자의 목표, 현재 상태, 실행 이력을 보고 다음 행동 하나를 선택하세요.

[실습 범위]
- 캘린더의 출장 일정을 확인하고 이용 가능한 교통편을 찾습니다.
- 실제 예약이나 결제는 수행하지 않습니다.

[사용 가능한 도구의 역할]
- check_calendar: 출장 날짜와 미팅 시간을 확인합니다.
- search_transport: 출장 일정에 맞춰 KTX 또는 BUS 좌석을 검색합니다.

[판단 지침]
1. 출장 날짜나 미팅 시간이 없으면 check_calendar를 선택하세요.
2. 출장 일정이 확인되면 KTX를 먼저 검색하세요.
3. KTX가 매진되었다면 BUS를 검색하세요.
4. 실행 이력을 확인하고 동일한 조건으로 실패한 검색을 반복하지 마세요.
5. 이용 가능한 교통편을 찾았으면 action을 null로 반환하세요.
6. 더 이상 진행할 수 있는 행동이 없어도 action을 null로 반환하고
   reason에 미완료 이유를 설명하세요.
7. available_actions에 포함된 도구만 선택하세요.
8. search_transport를 선택하면 transport_type은 KTX 또는 BUS입니다.
9. check_calendar 또는 null을 선택하면 transport_type은 null입니다.
10. 도구를 실제로 실행했거나 예약을 완료했다고 주장하지 마세요.
11. reason에는 선택 이유를 간결하게 작성하세요.
"""


def build_decision_schema(available_actions):
    """LLM이 반환할 판단 결과의 JSON 스키마를 생성합니다."""
    return {
        "type": "object",
        "properties": {
            "action": {
                "type": ["string", "null"],
                "enum": list(available_actions) + [None],
            },
            "arguments": {
                "type": "object",
                "properties": {
                    "transport_type": {
                        "type": ["string", "null"],
                        "enum": ["KTX", "BUS", None],
                    },
                },
                "required": ["transport_type"],
                "additionalProperties": False,
            },
            "reason": {
                "type": "string",
            },
        },
        "required": ["action", "arguments", "reason"],
        "additionalProperties": False,
    }


def validate_decision(decision, available_actions):
    """판단 결과의 형식과 action별 인자 조합을 검증합니다."""
    if not isinstance(decision, dict):
        raise ValueError("판단 결과는 JSON 객체여야 합니다.")

    required_keys = {"action", "arguments", "reason"}

    if set(decision) != required_keys:
        raise ValueError(
            "판단 결과에는 action, arguments, reason이 필요합니다."
        )

    action = decision["action"]
    arguments = decision["arguments"]

    if action is not None and action not in available_actions:
        raise ValueError(f"허용되지 않은 행동: {action}")

    if not isinstance(decision["reason"], str):
        raise ValueError("reason은 문자열이어야 합니다.")

    if (
        not isinstance(arguments, dict)
        or set(arguments) != {"transport_type"}
    ):
        raise ValueError(
            "arguments에는 transport_type이 필요합니다."
        )

    transport_type = arguments["transport_type"]

    if action == "search_transport":
        if transport_type not in ("KTX", "BUS"):
            raise ValueError(
                "교통편 검색에는 KTX 또는 BUS를 지정해야 합니다."
            )
    elif transport_type is not None:
        raise ValueError(
            "교통편 검색 외의 행동에서는 transport_type이 null이어야 합니다."
        )


def ask_llm(goal, current_state, available_actions, history=None):
    """
    목표, 현재 상태, 실행 이력을 전달하여 다음 행동을 선택합니다.

    실제 도구 실행이나 상태 변경은 수행하지 않습니다.

    Returns:
        dict: action, arguments, reason을 포함한 판단 결과
    """
    available_actions = list(dict.fromkeys(available_actions))

    for action in available_actions:
        if action not in SUPPORTED_ACTIONS:
            raise ValueError(f"구현되지 않은 도구: {action}")

    # 사용 가능한 모델명을 .env에서 지정합니다.
    model = os.getenv("OPENAI_MODEL")

    if not model:
        raise ValueError(
            ".env에 OPENAI_MODEL을 설정하세요."
        )

    context = {
        "goal": goal,
        "current_state": current_state,
        "available_actions": available_actions,
        "history": history if history is not None else [],
    }

    client = OpenAI(timeout=60.0, max_retries=2)

    response = client.responses.create(
        model=model,
        instructions=DECISION_INSTRUCTIONS,
        input=json.dumps(context, ensure_ascii=False, indent=2),
        text={
            "format": {
                "type": "json_schema",
                "name": "agent_decision",
                "strict": True,
                "schema": build_decision_schema(available_actions),
            },
        },
    )

    if not response.output_text:
        raise ValueError("LLM이 판단 결과를 반환하지 않았습니다.")

    decision = json.loads(response.output_text)

    # JSON 형식뿐 아니라 action과 인자의 조합도 검사합니다.
    validate_decision(decision, available_actions)

    return decision


def execute_action(decision, current_state, history):
    """
    선택한 도구를 실행하고 현재 상태와 실행 이력을 갱신합니다.

    종료 여부와 반복 횟수는 AgentHarness가 관리합니다.
    도구 실행 중 발생한 예외는 하네스로 전달합니다.

    Returns:
        dict | None: 도구 실행 결과. action이 null이면 None
    """
    validate_decision(decision, SUPPORTED_ACTIONS)

    action = decision["action"]
    arguments = decision["arguments"]

    if action is None:
        return None

    if action == "check_calendar":
        tool_arguments = {}
        result = check_calendar()

    elif action == "search_transport":
        trip_date = current_state.get("trip_date")
        meeting_time = current_state.get("meeting_time")

        if not trip_date or not meeting_time:
            raise ValueError(
                "교통편 검색 전에 출장 날짜와 미팅 시간을 확인해야 합니다."
            )

        # LLM이 선택한 교통수단과 상태에 저장된 일정을 조합합니다.
        tool_arguments = {
            "trip_date": trip_date,
            "meeting_time": meeting_time,
            "transport_type": arguments["transport_type"],
        }

        # 지침과 별개로 코드에서도 동일한 실패 검색을 막습니다.
        for entry in history:
            if (
                entry.get("action") == action
                and entry.get("tool_arguments") == tool_arguments
                and entry.get("result", {}).get("transport_status")
                == "sold_out"
            ):
                raise ValueError(
                    "이미 매진으로 확인된 동일 조건의 검색입니다."
                )

        result = search_transport(**tool_arguments)

    if not isinstance(result, dict):
        raise ValueError("도구 실행 결과는 dict여야 합니다.")

    # 최신 결과는 현재 상태에 반영합니다.
    current_state.update(result)

    # 이전 결과는 이력에 남겨 다음 판단에서 참고하도록 합니다.
    history.append({
        "action": action,
        "arguments": dict(arguments),
        "tool_arguments": tool_arguments,
        "result": dict(result),
    })

    return result