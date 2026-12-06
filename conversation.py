import json

from tool_config import tools
from tool_executor import execute_tool_call


def run_turn(client, messages, max_api_calls=5, *, allow_terminal_delete=False):
    todos_changed = False
    for api_calls in range(1, max_api_calls + 1):
        print("本轮API调用次数：", api_calls)

        try:
            response = client.chat.completions.create(
                model="deepseek-chat",
                messages=messages,
                tools=tools,
                tool_choice="auto",
            )
            message = response.choices[0].message

        except Exception as error:
            error_message = f"API请求失败：{error}"
            print(error_message)

            messages.append({
                "role": "assistant",
                "content": error_message,
            })
            return {"status": "api_error", "message": error_message,"todos_changed": todos_changed,}
        if not allow_terminal_delete and message.tool_calls and any(
            call.function.name == "delete_todo" for call in message.tool_calls
        ):
            if len(message.tool_calls) == 1:
                try:
                    arguments = json.loads(message.tool_calls[0].function.arguments)
                except json.JSONDecodeError:
                    arguments = None

                todo_id = arguments.get("todo_id") if isinstance(arguments, dict) else None
                if type(todo_id) is int and todo_id > 0:
                    return {"status": "delete_requested", "todo_id": todo_id,"todos_changed": todos_changed,}
            notice = "未执行删除。请使用待办列表里的「删除」按钮确认。"
            messages.append({"role": "assistant", "content": notice})
            return {"status": "delete_blocked", "message": notice,"todos_changed": todos_changed,}
        messages.append(message)

        if message.tool_calls:
            for tool_call in message.tool_calls:
                result = execute_tool_call(tool_call)
                if (
                    tool_call.function.name in {"add_todo", "update_todo", "complete_todo"}
                    and result.get("success") is True
                ):
                    todos_changed = True
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(result, ensure_ascii=False),
                })
        else:
            print("模型最终回答：", message.content)
            return {"status": "ok", "message": message.content,"todos_changed": todos_changed,}

    print("本轮API调用次数达到上限，任务已停止")
    stop_message = (
    "本轮已达到请求次数上限，尚未生成最终答复。"
    "此前工具调用已执行并返回结果。"
    )
    print(stop_message)
    messages.append({
        "role": "assistant",
        "content": stop_message,
    })
    return {
        "status": "limit_reached",
        "message": stop_message,
        "todos_changed": todos_changed,
    }