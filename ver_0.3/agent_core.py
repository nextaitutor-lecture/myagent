"""
파일 : agent_core.py 
역할 : Agent의 판단과 행동 실행 제어
주요 함수 : ask_llm(), execute_action()
"""

import json
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from agent_tools import check_calendar, search_transport

# 프로젝트 루트
PROJECT_ROOT = Path(r"D:\nextaitutor\myagent")

# Python 모듈 검색 경로에 추가
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
    
# OpenAI API 클라이언트 생성
client = OpenAI()

def ask_llm(goal, current_state, available_actions, history=None):
  """
  현재 상태와 실행 이력을 바탕으로 LLM이 다음 행동을 선택합니다.
  
  Args:
    goal (str) : 사용자가 달성하려는 목표
    current_state (dict) : 현재까지 확인된 출장 정보
    available_actions (list) : 실행 가능한 행동 목록
    history (list) : 이전 행동과 실행 결과 기록
  
  Returns:
    dict: 선택한 행동(action)과 선택 이유(reason)
          적절한 행동이 없으면 action은 None    
  """
  
  context = {
    "goal": goal,
    "current_state": current_state,
    "available_actions": available_actions,
    "history": history if history is not None else [],
  }

  context_input =json.dumps(context, ensure_ascii=False)
  
  print("===== LLM에 전달하는 Context =====")    
  print(context_input)

  response = client.responses.create(
      model="gpt-5.6",    
      input=context_input,
      instructions=(
        "당신은 출장 준비 AI Agent의 판단 역할입니다. "
        "목표, 현재 상태, 실행 이력을 보고 다음 행동 하나를 선택하세요. "
        "실행 이력에 동일 조건의 실패가 있다면 무의미하게 반복하지 마세요. "
        "available_actions에 있는 행동만 선택하세요. "
        "행동을 실제로 실행했다고 주장하지 마세요. "
      ),        
      text={
        "format": {
            "type": "json_schema",
            "name": "agent_decision",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "action": {"type": ["string", "null"]},
                    "reason": {"type": "string"},
                },
                "required": ["action", "reason"],
                "additionalProperties": False,
            },
        }
      },
  )

  decision = json.loads(response.output_text)

  if decision["action"] is not None:
    if decision["action"] not in available_actions:
      raise ValueError(f"허용되지 않은 행동: {decision['action']}")

  return json.loads(response.output_text)

def execute_action(decision, current_state, history):
  """
  선택한 도구를 실행하고 현재 상태와 실행 이력을 갱신합니다.
  """
  
  action = decision["action"]
  
  if action == "check_calendar":
    result = check_calendar()
    
  elif action == "search_transport":
    result = search_transport(
      current_state["trip_date"],
      current_state["meeting_time"]
    )

  elif action is None:
    print("실행할 다음 행동이 없습니다.")
    return None
  
  else:
    raise ValueError(f"지원하지 않는 행동: {action}")
  
  current_state.update(result)
  
  history.append({
   "action": action,
   "result": result
  })  
  
  return result