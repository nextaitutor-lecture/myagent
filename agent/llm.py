import json
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

# 프로젝트 루트의 .env 파일 로드
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

client = OpenAI()


def ask_llm(goal, current_state, available_actions):
    prompt = f"""
당신은 AI Agent의 판단 역할을 합니다.

현재 상황에서 다음에 할 일을 하나 골라주고, 그 이유도 알려줘

[Goal]
{goal}

[Current State]
{json.dumps(current_state, ensure_ascii=False, indent=2)}

[Available Actions]
{json.dumps(available_actions, ensure_ascii=False, indent=2)}

다음 JSON 형식으로만 답하세요.

{{
    "action": "선택한 action",
    "reason": "이 행동을 선택한 이유"
}}
"""
    print("===== LLM에 전달하는 프롬프트 =====")
    print(prompt)
    
    response = client.responses.create(
        model="gpt-5.6",
        input=prompt
    )

    return json.loads(response.output_text)