import json
from pathlib import Path
from uuid import uuid4

from agent_core import ask_llm, execute_action

CHECKPOINT_DIR = Path(__file__).resolve().parent / 'checkpoints'
ACTIONS = ['check_calendar', 'search_transport']

def _checkpoint_path(run_id):
  if not run_id or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-' for c in run_id):
    raise ValueError('올바르지 않은 실행 ID입니다.')
  return CHECKPOINT_DIR / f'{run_id}.json'

def interrupt(goal, current_state, history, decision, step_count, max_steps):
  """도구 실행 전에 실행 정보를 저장하고 승인을 기다립니다."""
  CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
  run_id = str(uuid4())
  checkpoint = {
    'status': 'WAITING_APPROVAL',
    'goal': goal,
    'current_state': current_state,
    'history': history,
    'pending_decision': decision,
    'step_count': step_count,
    'max_steps': max_steps,
  }  
  _checkpoint_path(run_id).write_text(
    json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding='utf-8'
  )
  return {'status': 'WAITING_APPROVAL', 'run_id': run_id, 'pending_decision': decision}
  
def _execute_and_record(decision, current_state, history):
  result = execute_action(decision)
  current_state.update(result)
  history.append({'action': decision['action'], 'arguments': decision['arguments'],
                  'reason': decision['reason'], 'result': result})
  return result

def run_until_interrupt(goal, max_steps=5):
  """좌석이 확인된 교통편을 예약하기 전에 승인을 요청합니다."""
  if max_steps < 1:
    raise ValueError('max_steps는 1 이상이어야 합니다.')
  current_state = dict(trip_date=None, meeting_time=None, transport_type=None,
                       transport_status=None, transport_message=None)
  history = []
  
  for step_count in range(1, max_steps + 1):
    available_actions = ACTIONS
    if current_state['transport_status'] == 'available':
      available_actions = [*ACTIONS, 'book_transport']
    decision = ask_llm(goal, current_state, available_actions, history)
    if decision['action'] is None:
      return {'status': 'SUCCESS' if current_state['transport_status'] == 'available' else 'INCOMPLETE',
              'current_state': current_state, 'history': history}
    if decision['action'] == 'book_transport':
      if current_state['transport_status'] != 'available' or any(
        decision['arguments'][key] != current_state[key]
        for key in ('trip_date', 'meeting_time', 'transport_type')
      ):
        raise ValueError('좌석이 확인된 교통편만 예약할 수 있습니다.')
      return interrupt(goal, current_state, history, decision, step_count, max_steps)

    if decision['action'] == 'search_transport' and any(
      decision['arguments'][key] != current_state[key]
      for key in ('trip_date', 'meeting_time')
    ):
      raise ValueError('확인된 출장 일정으로만 교통편을 검색할 수 있습니다.')
    
    _execute_and_record(decision, current_state, history)
    
  return {'status': 'MAX_STEPS', 'current_state': current_state, 'history': history}

def resume(run_id, approved):
  """승인 결과를 적용한 뒤 저장된 상태에서 루프를 이어갑니다."""
  path = _checkpoint_path(run_id)
  checkpoint = json.loads(path.read_text(encoding='utf-8'))
  if checkpoint['status'] != 'WAITING_APPROVAL':
    raise ValueError('이미 처리된 승인 요청입니다.')
  
  current_state = checkpoint['current_state']
  history = checkpoint['history']
  decision = checkpoint['pending_decision']
  
  if not approved:
    checkpoint['status'] = 'REJECTED'
    path.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'status': 'REJECTED', 'current_state': current_state, 'history': history}
  
  # 실습용 : 중복 재개를 막기 위해 먼저 상태르르 변경합니다.
  # 실제 운영에서는 원자적 상태 전환 및 도구의 멱등성 보장이 필요합니다.
  checkpoint['status'] = 'RESUMING'
  path.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding='utf-8')
  result = _execute_and_record(decision, current_state, history)
  
  status = 'MAX_STEPS'
  reason = '최대 판단 횟수에 도달했습니다.'
  # 승인된 예약은 마지막 행동입니다. 이전 검색 체크포인트는 기존 루프를 이어갑니다.
  if decision['action'] == 'book_transport':
    status = 'SUCCESS'
    reason = result['reservation_message']
  else:
    for _ in range(checkpoint['step_count'] + 1, checkpoint['max_steps'] + 1):
      next_decision = ask_llm(checkpoint['goal'], current_state, ACTIONS, history)
      if next_decision['action'] is None:
        status = 'SUCCESS' if current_state['transport_status'] == 'available' else 'INCOMPLETE'
        reason = next_decision['reason']
        break
      _execute_and_record(next_decision, current_state, history)
    
  checkpoint.update(status=status, current_state=current_state, history=history, pending_decision=None)
  path.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding='utf-8')
  return {'status': status, 'reason': reason,
          'current_state': current_state, 'history': history} 

def run_with_approval(goal, request_approval, max_steps=5):
  """에이전트를 실행하고 승인 대기 상태에서만 사용자 응답을 받습니다."""
  result = run_until_interrupt(goal, max_steps=max_steps)
  while result['status'] == 'WAITING_APPROVAL':
    approved = request_approval(result['pending_decision'])
    result = resume(result['run_id'], approved=approved)
  return result
