# agent_harness.py

import json
import logging
from copy import deepcopy

from agent_core import ask_llm, execute_action

logger = logging.getLogger(__name__)

class AgentHarness:
  """LLM의 판단과 도구 실행을 연결하고 진행 상태를 관리합니다."""
  
  def __init__(self, goal, max_steps=6):
    """목표, 상태, 실행 이력과 실행 제한을 초기화합니다."""
    self.goal = goal
    self.max_steps = max_steps
    self.step_count = 0
    self.status = "RUNNING"
    
    self.current_state = {
      "trip_date": None,
      "meeting_time": None,
      "transport_status": None,
    }
    
    # 실제 구현된 도구만 허용합니다.
    self.available_actions = [
      "check_calendar",
      "search_transport"
    ]
    
    self.history = []
    
    logger.info(
      "[초기화] 목표=%s | 최대 단계=%s",
      self.goal,
      self.max_steps,
    )
    
  def _debug_data(self, label, data):
    """상태와 판단 결과 등을 읽기 쉬운 JSON으로 출력합니다."""
    if logger.isEnabledFor(logging.DEBUG):
      logger.debug(
        "%s\n%s",
        label,
        json.dumps(
          data, ensure_ascii=False, indent=2, default=str),
      )   
    
  def step(self):
    """판단과 실행을 한 단계 진행하고 결과를 반환합니다."""
    if self.status != "RUNNING":
      logger.info("[실행 생략] 이미 종료된 상태입니다. status=%s", self.status,)
      return {"status": self.status}

    if self.step_count >= self.max_steps:
      self.status = "LIMIT_REACHED"
      
      logger.warning("[실행 제한] 최대 %단계에 도달했습니다.", self.max_steps,)
      return {"status": self.status}
    
    self.step_count += 1
    
    try:
      # 1. LLM에 전달할 입력 확인
      self._debug_data(
        "[LLM 입력]", 
        {
          "goal": self.goal,
          "current_state": self.current_state,
          "available_actions": self.available_actions,
          "history": self.history,
        },
      )
      
      logger.info("[판단 요청] LLM이 다음 행동을 선택합니다.")
      
      decision = ask_llm(
        goal = self.goal,
        current_state=self.current_state,
        available_actions=self.available_actions,
        history=self.history,
      )
      
      # 2. 판단 결과 확인
      self._debug_data("[LLM 판단 결과]", decision)
      
      logger.info(
        "[선택] action=%s | 이유=%s",
        decision["action"],
        decision["reason"],  
      )
      
      # 2. LLM이 종료를 선택해도 실제 결과를 확인합니다.
      phase = "종료 확인"
      
      if decision["action"] is None:
        self.status = (
          "SUCCESS"
          if self.current_state.get("transport_status") == "available"
          else "INCOMPLETE"
        ) 
        
        logger.info("[종료 판단] action=null | status=%s", self.status,)
        
        return {
          "status": self.status,
          "decision": decision,
        }
        
      # 4. 실행 전 상태를 복사하여 변경 내용 비교
      phase = "도구 실행"
      
      before_state = deepcopy(self.current_state)
      before_history_count = len(self.history)
      
      logger.info(
        "[도구 실행] action=%s | arguments=%s",
        decision["action"],
        decision["arguments"],            
      )
      
      # execution_action()이 상태와 이력도 갱신합니다.
      result = execute_action(
        decision,
        self.current_state,
        self.history,
      )
      
      self._debug_data("[도구 실행 결과]", result)
      
      # 5. 상태 변경과 새로 추가된 이력 확인
      phase = "상태 확인"
      
      changed_keys = [
        key 
        for key in self.current_state
        if (
          key not in before_state
          or before_state[key] != self.current_state[key]
        )
      ]
      
      changes = {
        key : {
          "before": before_state.get(key),
          "after": self.current_state[key], 
        }
        for key in changed_keys
      }
      
      self._debug_data("[상태 변경]", changes)
      self._debug_data("[현재 상태]", self.current_state)
      
      self._debug_data(
        "[추가된 실행 이력]",
        self.history[before_history_count]  
      )
      
      logger.info(
        "[이력 갱신] %s건 -> %s건",
        before_history_count,
        len(self.history),
      )
      
      # 6. 실습의 완료 조건 확인
      if self.current_state.get("transport_status") == "available":
        self.status = "SUCCESS"
      
        logger.info(
          "[완료] 이용 가능한 교통편을 찾았습니다.  "
          "transport_type=%s",
          self.current_state.get("transport_type")
        )
      else:
        logger.info(
          "[계속] 완료 조건을 충족하지 않아 "
          "다음 판단이 필요합니다." 
        )
        
      return {
        "status": self.status,
        "decision": decision,
        "result": result,
      }
      
    except Exception as error:
      # 오류를 기록하고 중단합니다.
      self.status = "ERROR"
      
      self.history.append({
        "step": self.step_count,
        "phase": phase,
        "error": str(error),
      }) 
      
      # 오류 메시지와 traceback을 함께 출력합니다.
      logger.exception(
        "[오류] STEP %s | 위치=%s",
        self.step_count,
        phase,
      )
      
      return {
        "status": self.status,
        "error": str(error),
      }
    finally:
      logger.info(
        "======== STEP %s 종료 | status=%s =========",
        self.step_count,
        self.status,
      )
  
  def run(self):
    """종료 조건이나 실행 제한에 도달할 때까지 반복합니다."""
    logger.info("[자동 실행 시작]")
    
    while self.status == "RUNNING":
      self.step()
      
    logger.info(
      "[자동 실행 종료] status=%s | 진행 단계=%s",
      self.status,
      self.step_count,
    )
    
    return {
      "status": self.status,
      "current_state": self.current_state,
      "history": self.history,
    }