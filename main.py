import sys
from database import create_database
from conversation import run_turn
from chat_context import create_messages
from ai_client import create_client

try:
    client = create_client()
except ValueError as error:
    print(error)
    sys.exit(1)

create_database()

MAX_API_CALLS = 5

messages = create_messages()

while True:
    question = input("请输入需求：")

    if question == "exit":
        break
    
    elif question == "clear":
        messages = create_messages()

        print("对话历史已清空")
        continue

    messages.append({
        "role": "user",
        "content": question
    })
        
    run_turn(client, messages, max_api_calls=MAX_API_CALLS, allow_terminal_delete=True)