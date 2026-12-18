from contextlib import asynccontextmanager
from pathlib import Path
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
import database
from ai_client import create_client
from chat_context import create_messages
from conversation import run_turn
from uuid import UUID
from threading import Lock
from time import monotonic


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.create_database()
    yield


app = FastAPI(lifespan=lifespan)

class TodoCreate(BaseModel):
    content: str
    deadline: str
    request_id: UUID | None = None

class TodoUpdate(BaseModel):
    content: str
    deadline: str

class ChatRequest(BaseModel):
    question: str
    conversation_id: UUID | None = None

@app.get("/")
def home():
    html_path = Path(__file__).resolve().parent / "static" / "index.html"
    return FileResponse(html_path)


@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.get("/todos")
def list_todos(status: str | None = None):
    try:
        return database.get_todos(status=status)
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

@app.get("/todos/stats")
def todo_stats():
    return database.get_todo_stats()

@app.post("/todos", status_code=201)
def create_todo(todo: TodoCreate):
    try:
        return database.add_todo(
            content=todo.content,
            deadline=todo.deadline,
            request_id=todo.request_id
        )
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )
    except database.RequestIdConflictError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error)
        )


CHAT_IDLE_SECONDS = 30 * 60
chat_histories: dict[UUID, tuple[list, float]] = {}
chat_histories_lock = Lock()
active_chat_ids: set[UUID] = set()

def get_chat_messages(conversation_id: UUID | None) -> list:
    if conversation_id is None:
        return create_messages()

    with chat_histories_lock:
        now = monotonic()
        expired_ids = [
            session_id
            for session_id, (_, last_seen) in chat_histories.items()
            if now - last_seen >= CHAT_IDLE_SECONDS
            and (session_id == conversation_id or session_id not in active_chat_ids)
        ]
        for session_id in expired_ids:
            del chat_histories[session_id]

        if conversation_id in chat_histories:
            messages, _ = chat_histories[conversation_id]
        else:
            messages = create_messages()

        chat_histories[conversation_id] = (messages, now)
        return messages

MAX_CHAT_TURNS = 6


def trim_chat_history(messages: list) -> None:
    turn_starts = [
        i
        for i, message in enumerate(messages)
        if isinstance(message, dict) and message.get("role") == "user"
    ]

    if len(turn_starts) > MAX_CHAT_TURNS:
        first_kept = turn_starts[-MAX_CHAT_TURNS]
        del messages[1:first_kept]

@app.post("/chat")
def chat(request: ChatRequest):
    try:
        client = create_client()
    except ValueError as error:
        raise HTTPException(status_code=503, detail="聊天服务未配置") from error

    claimed = False
    try:
        conversation_id = request.conversation_id
        if conversation_id is not None:
            with chat_histories_lock:
                if conversation_id in active_chat_ids:
                    raise HTTPException(
                        status_code=409,
                        detail="上一条消息还在处理，请稍后再试。",
                    )
                active_chat_ids.add(conversation_id)
                claimed = True
        messages = get_chat_messages(request.conversation_id)
        messages.append({"role": "user", "content": request.question})
        result = run_turn(client, messages)
        trim_chat_history(messages)
        todos_changed = result["todos_changed"]
        if result["status"] == "api_error":
            return JSONResponse(
                status_code=502,
                content={
                    "detail": "模型请求失败，请稍后再试。",
                    "todos_changed": todos_changed,
                },
            )
        if result["status"] == "delete_requested":
            try:
                todo = database.get_todo(todo_id=result["todo_id"])
            except (ValueError, OverflowError):
                return JSONResponse(
                    status_code=400,
                    content={"detail": "待办编号无效。", "todos_changed": todos_changed},
                )

            if todo is None:
                return JSONResponse(
                    status_code=404,
                    content={"detail": "找不到要删除的待办。", "todos_changed": todos_changed},
                )

            return {
                "status": "delete_confirmation_required",
                "answer": f"准备删除 #{todo['id']}：{todo['content']}。尚未删除。",
                "todo": {"id": todo["id"], "content": todo["content"]},
                "todos_changed": todos_changed,
            }
        return {
            "status": result["status"],
            "answer": result["message"],
            "todos_changed": todos_changed,
        }
    finally:
        if claimed:
            with chat_histories_lock:
                active_chat_ids.remove(conversation_id)
        client.close()

@app.post("/todos/{todo_id}/complete")
def complete_todo(todo_id: int):
    try:
        return database.complete_todo(todo_id=todo_id)
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

@app.delete("/todos/{todo_id}")
def delete_todo(todo_id: int):
    try:
        return database.delete_todo(todo_id=todo_id)
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

@app.patch("/todos/{todo_id}")
def update_todo(todo_id: int, todo: TodoUpdate):
    try:
        return database.update_todo(
            todo_id=todo_id,
            content=todo.content,
            deadline=todo.deadline
        )
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )
