import json
import unittest
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

import database
from web_api import app, get_chat_messages, trim_chat_history


class WebApiTests(unittest.TestCase):
    def setUp(self):
        temp_dir = TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.addCleanup(setattr, database, "DATA_FILE", database.DATA_FILE)

        database.DATA_FILE = Path(temp_dir.name) / "test_todos.db"

    def test_health(self):
        with TestClient(app) as client:
            response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
    
    def test_list_todos_passes_status(self):
        expected = [
            {
                "id": 1,
                "content": "学习接口测试",
                "status": "未完成",
                "deadline": "2026-12-31"
            }
        ]

        with patch(
            "web_api.database.get_todos",
            return_value=expected
        ) as fake_get:
            with TestClient(app) as client:
                response = client.get(
                    "/todos",
                    params={"status": "未完成"}
                )

        fake_get.assert_called_once_with(status="未完成")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)

    def test_list_todos_without_status(self):
        with patch(
            "web_api.database.get_todos",
            return_value=[]
        ) as fake_get:
            with TestClient(app) as client:
                response = client.get("/todos")

        fake_get.assert_called_once_with(status=None)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_list_todos_with_invalid_status(self):
        error_message = "状态必须是已完成或未完成"

        with patch(
            "web_api.database.get_todos",
            side_effect=ValueError(error_message)
        ) as fake_get:
            with TestClient(app) as client:
                response = client.get(
                    "/todos",
                    params={"status": "随便写"}
                )

        fake_get.assert_called_once_with(status="随便写")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"detail": error_message}
        )
    
    def test_todo_stats(self):
        expected = {
            "total": 3,
            "pending": 2,
            "completed": 1
        }

        with patch(
            "web_api.database.get_todo_stats",
            return_value=expected
        ) as fake_stats:
            with TestClient(app) as client:
                response = client.get("/todos/stats")

        fake_stats.assert_called_once_with()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)

    def test_home_returns_html(self):
        with TestClient(app) as client:
            response = client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn("我的待办事项", response.text)

    def test_create_todo(self):
        expected = {
            "id": 1,
            "content": "学习 POST 请求",
            "status": "未完成",
            "deadline": "2026-12-01"
        }

        with patch(
            "web_api.database.add_todo",
            return_value=expected
        ) as fake_add:
            with TestClient(app) as client:
                response = client.post(
                    "/todos",
                    json={
                        "content": "学习 POST 请求",
                        "deadline": "2026-12-01"
                    }
                )

            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json(), expected)
            fake_add.assert_called_once_with(
                content="学习 POST 请求",
                deadline="2026-12-01",
                request_id=None
            )

    def test_create_todo_with_invalid_content(self):
        error_message = "待办内容不能为空"

        with patch(
            "web_api.database.add_todo",
            side_effect=ValueError(error_message)
        ) as fake_add:
            with TestClient(app) as client:
                response = client.post(
                    "/todos",
                    json={
                        "content": "",
                        "deadline": "2026-12-01"
                    }
                )

            self.assertEqual(response.status_code, 400)
            self.assertEqual(
                response.json(),
                {"detail": error_message}
            )
            fake_add.assert_called_once_with(
                content="",
                deadline="2026-12-01",
                request_id=None
            )

    def test_create_todo_without_deadline(self):
        with patch("web_api.database.add_todo") as fake_add:
            with TestClient(app) as client:
                response = client.post(
                    "/todos",
                    json={"content": "学习 POST 请求"}
                )

            self.assertEqual(response.status_code, 422)
            fake_add.assert_not_called()

    def test_complete_todo(self):
        expected = {
            "id": 3,
            "content": "学习完成待办接口",
            "status": "已完成",
            "deadline": "2026-12-01"
        }

        with patch(
            "web_api.database.complete_todo",
            return_value=expected
        ) as fake_complete:
            with TestClient(app) as client:
                response = client.post("/todos/3/complete")

        fake_complete.assert_called_once_with(todo_id=3)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)

    def test_complete_todo_already_completed(self):
        error_message = "该待办已经完成"

        with patch(
            "web_api.database.complete_todo",
            side_effect=ValueError(error_message)
        ) as fake_complete:
            with TestClient(app) as client:
                response = client.post("/todos/3/complete")

        fake_complete.assert_called_once_with(todo_id=3)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"detail": error_message}
        )

    def test_complete_todo_with_non_integer_id(self):
        with patch(
            "web_api.database.complete_todo"
        ) as fake_complete:
            with TestClient(app) as client:
                response = client.post("/todos/abc/complete")

        self.assertEqual(response.status_code, 422)
        fake_complete.assert_not_called()

    def test_delete_todo(self):
        expected = {
            "id": 3,
            "content": "验证删除接口",
            "status": "未完成",
            "deadline": "2026-12-01",
        }

        with patch(
            "web_api.database.delete_todo",
            return_value=expected,
        ) as mock_delete:
            with TestClient(app) as client:
                response = client.delete("/todos/3")
        mock_delete.assert_called_once_with(todo_id=3)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)

    def test_delete_todo_not_found(self):
        with patch(
            "web_api.database.delete_todo",
            side_effect=ValueError("待办编号不存在"),
        ) as mock_delete:
            with TestClient(app) as client:
                response = client.delete("/todos/999")

        mock_delete.assert_called_once_with(todo_id=999)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"detail": "待办编号不存在"},
        )

    def test_delete_todo_with_invalid_id(self):
        with patch("web_api.database.delete_todo") as mock_delete:
            with TestClient(app) as client:
                response = client.delete("/todos/abc")
        self.assertEqual(response.status_code, 422)
        mock_delete.assert_not_called()

    def test_update_todo(self):
        expected = {
            "id": 3,
            "content": "修改后的待办",
            "status": "未完成",
            "deadline": "2026-12-15",
        }

        with patch(
            "web_api.database.update_todo",
            return_value=expected,
        ) as fake_update:
            with TestClient(app) as client:
                response = client.patch(
                    "/todos/3",
                    json={
                        "content": "修改后的待办",
                        "deadline": "2026-12-15",
                    },
                )

        fake_update.assert_called_once_with(
            todo_id=3,
            content="修改后的待办",
            deadline="2026-12-15",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)

    def test_update_todo_with_invalid_content(self):
        with patch(
            "web_api.database.update_todo",
            side_effect=ValueError("待办内容不能为空"),
        ) as fake_update:
            with TestClient(app) as client:
                response = client.patch(
                    "/todos/3",
                    json={
                        "content": "",
                        "deadline": "2026-12-15",
                    },
                )

        fake_update.assert_called_once_with(
            todo_id=3,
            content="",
            deadline="2026-12-15",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"detail": "待办内容不能为空"},
        )

    def test_update_todo_without_deadline(self):
        with patch("web_api.database.update_todo") as fake_update:
            with TestClient(app) as client:
                response = client.patch(
                    "/todos/3",
                    json={"content": "修改后的待办"},
                )

        self.assertEqual(response.status_code, 422)
        fake_update.assert_not_called()

    def test_update_todo_with_non_integer_id(self):
        with patch("web_api.database.update_todo") as fake_update:
            with TestClient(app) as client:
                response = client.patch(
                    "/todos/abc",
                    json={
                        "content": "修改后的待办",
                        "deadline": "2026-12-15",
                    },
                )

        self.assertEqual(response.status_code, 422)
        fake_update.assert_not_called()
    def test_chat_returns_answer(self):
        with patch("web_api.create_client") as fake_create_client:
            with patch("web_api.run_turn", return_value={"status": "ok", "message": "模拟回答","todos_changed": True}) as fake_run_turn:
                with TestClient(app) as client:
                    response = client.post("/chat", json={"question": "查看待办"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "answer": "模拟回答","todos_changed": True})

        fake_run_turn.assert_called_once()
        ai_client, messages = fake_run_turn.call_args.args
        self.assertIs(ai_client, fake_create_client.return_value)
        self.assertEqual(messages[-1], {"role": "user", "content": "查看待办"})

    def test_chat_returns_502_when_model_request_fails(self):
        with patch("web_api.create_client"):
            with patch("web_api.run_turn", return_value={
                "status": "api_error",
                "message": "模拟内部错误",
                "todos_changed": True,
            }):
                with TestClient(app) as client:
                    response = client.post("/chat", json={"question": "查看待办"})

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json(), {
            "detail": "模型请求失败，请稍后再试。",
            "todos_changed": True,
        })
    def test_chat_blocks_terminal_delete(self):
        tool_call = SimpleNamespace(
            id="call_delete_1",
            function=SimpleNamespace(name="delete_todo", arguments='{"todo_id": 8}'),
        )
        reply = SimpleNamespace(content=None, tool_calls=[tool_call])

        with patch("web_api.create_client") as fake_create_client:
            model = fake_create_client.return_value.chat.completions.create
            model.return_value = SimpleNamespace(
                choices=[SimpleNamespace(message=reply)]
            )

            with patch("conversation.execute_tool_call") as fake_execute:
                with (
                    patch("web_api.database.get_todo", return_value={
                        "id": 8, "content": "买牛奶",
                    }) as fake_get_todo,
                    patch("web_api.database.delete_todo") as fake_delete,
                    TestClient(app) as client,
                ):
                    response = client.post("/chat", json={"question": "删除第 8 条待办"})

        fake_execute.assert_not_called()
        self.assertEqual(response.status_code, 200)
        fake_get_todo.assert_called_once_with(todo_id=8)
        fake_delete.assert_not_called()
        self.assertEqual(response.json(), {
            "status": "delete_confirmation_required",
            "answer": "准备删除 #8：买牛奶。尚未删除。",
            "todo": {"id": 8, "content": "买牛奶"},
            "todos_changed": False,
        })
    def test_chat_history_is_separate_for_each_conversation(self):
        first_id = str(uuid4())
        second_id = str(uuid4())
        snapshots = []

        def fake_run_turn(client, messages):
            snapshots.append(messages.copy())
            messages.append({"role": "assistant", "content": "收到"})
            return {"status": "ok", "message": "收到", "todos_changed": False}

        with patch("web_api.create_client"), patch(
            "web_api.run_turn", side_effect=fake_run_turn
        ):
            with TestClient(app) as client:
                for conversation_id, question in (
                    (first_id, "记住代号蓝鲸"),
                    (first_id, "我的代号是什么？"),
                    (second_id, "我的代号是什么？"),
                    (None, "记住单轮代号"),
                    (None, "我的代号是什么？"),
                ):
                    payload = {"question": question}
                    if conversation_id is not None:
                        payload["conversation_id"] = conversation_id
                    response = client.post(
                        "/chat",
                        json=payload,
                    )
                    self.assertEqual(response.status_code, 200)

        self.assertEqual(snapshots[1][1:], [
            {"role": "user", "content": "记住代号蓝鲸"},
            {"role": "assistant", "content": "收到"},
            {"role": "user", "content": "我的代号是什么？"},
        ])
        self.assertEqual(snapshots[2][1:], [
            {"role": "user", "content": "我的代号是什么？"},
        ])
        self.assertEqual(snapshots[3][1:], [
            {"role": "user", "content": "记住单轮代号"},
        ])
        self.assertEqual(snapshots[4][1:], [
            {"role": "user", "content": "我的代号是什么？"},
        ])

    def test_trim_chat_history_keeps_whole_turns(self):
        system = {"role": "system", "content": "系统提示"}
        turns = [
            [
                {"role": "user", "content": f"问题 {i}"},
                {"role": "assistant", "tool_calls": [{"id": f"call_{i}"}]},
                {"role": "tool", "tool_call_id": f"call_{i}", "content": "执行成功"},
                {"role": "assistant", "content": f"回答 {i}"},
            ]
            for i in range(1, 8)
        ]
        messages = [system]
        for turn in turns:
            messages.extend(turn)

        trim_chat_history(messages)

        expected = [system]
        for turn in turns[1:]:
            expected.extend(turn)

        self.assertEqual(messages, expected)
        self.assertIs(messages[0], system)

    def test_get_chat_messages_removes_idle_conversations(self):
        id_a, id_b = uuid4(), uuid4()
        histories = {}

        with patch("web_api.chat_histories", histories), patch(
            "web_api.monotonic", side_effect=[0, 900, 1800, 2700, 2700]
        ):
            messages_a = get_chat_messages(id_a)                 # 第 0 分钟：创建 A
            self.assertIs(get_chat_messages(id_a), messages_a)   # 第 15 分钟：A 续期

            messages_b = get_chat_messages(id_b)                 # 第 30 分钟：创建 B
            self.assertIn(id_a, histories)                      # A 只闲置了 15 分钟

            self.assertIs(get_chat_messages(id_b), messages_b)   # 第 45 分钟：B 触发清理
            self.assertNotIn(id_a, histories)                   # A 恰好闲置满 30 分钟
            self.assertIsNot(get_chat_messages(id_a), messages_a)  # A 再来，创建新列表
    def test_chat_rejects_overlapping_requests_for_same_id(self):
        conversation_id = str(uuid4())
        started = Event()
        release = Event()
        first_messages = []

        def fake_run_turn(client, messages):
            if messages[-1]["content"] == "第一条":
                first_messages.append(messages)
                started.set()
                if not release.wait(timeout=10):
                    raise TimeoutError("测试没有放行第一条请求")
            return {"status": "ok", "message": "收到", "todos_changed": False}

        with patch("web_api.create_client"), patch(
            "web_api.run_turn", side_effect=fake_run_turn
        ):
            with TestClient(app) as first_client, TestClient(app) as client:
                with ThreadPoolExecutor(max_workers=1) as pool:
                    first = pool.submit(first_client.post, "/chat", json={
                        "question": "第一条",
                        "conversation_id": conversation_id,
                    })

                    try:
                        self.assertTrue(started.wait(timeout=10))
                        same_id = {"question": "再发一条", "conversation_id": conversation_id}
                        self.assertEqual(client.post("/chat", json=same_id).status_code, 409)
                        self.assertEqual(client.post("/chat", json=same_id).status_code, 409)
                        self.assertEqual(first_messages[0][1:], [
                            {"role": "user", "content": "第一条"},
                        ])
                        other_id = {"question": "另一会话", "conversation_id": str(uuid4())}
                        self.assertEqual(client.post("/chat", json=other_id).status_code, 200)
                    finally:
                        release.set()

                    self.assertEqual(first.result(timeout=10).status_code, 200)
                    self.assertEqual(client.post("/chat", json=same_id).status_code, 200)
    def test_chat_releases_session_after_exception(self):
        conversation_id = str(uuid4())
        payload = {"question": "测试异常后重试", "conversation_id": conversation_id}
        with patch("web_api.create_client"), patch(
            "web_api.run_turn",
            side_effect=[
                RuntimeError("模拟意外异常"),
                {"status": "ok", "message": "收到", "todos_changed": False},
            ],
        ):
            with TestClient(app, raise_server_exceptions=False) as client:
                self.assertEqual(client.post("/chat", json=payload).status_code, 500)
                self.assertEqual(client.post("/chat", json=payload).status_code, 200)

    def test_chat_cleanup_keeps_other_active_conversations(self):
        current_id, other_id = uuid4(), uuid4()
        old_current = [{"role": "user", "content": "旧消息"}]
        other_messages = [{"role": "user", "content": "处理中"}]
        histories = {
            current_id: (old_current, 0),
            other_id: (other_messages, 0),
        }

        with patch("web_api.chat_histories", histories), patch(
            "web_api.active_chat_ids", {current_id, other_id}
        ), patch("web_api.monotonic", return_value=1800):
            self.assertIsNot(get_chat_messages(current_id), old_current)
            self.assertIs(histories[other_id][0], other_messages)

    def test_add_twice(self):
        payload = {"content": "核对物料表", "deadline": "2027-03-01"}
        with TestClient(app) as client:
            response_1 = client.post("/todos", json=payload)
            response_2 = client.post("/todos", json=payload)
            response = client.get("/todos")

        self.assertEqual(response_1.status_code, 201)
        self.assertEqual(response_2.status_code, 201)
        expected = {**payload, "status": "未完成"}
        self.assertEqual(response_1.json(), {**expected, "id": 1})
        self.assertEqual(response_2.json(), {**expected, "id": 2})

        self.assertEqual(response.status_code, 200)
        todos = response.json()
        self.assertIsInstance(todos, list)
        self.assertEqual(len(todos), 2)

    def test_add_twice_with_request_id(self):
        payload = {
            "content": "核对物料表",
            "deadline": "2027-03-01",
            "request_id": "550e8400-e29b-41d4-a716-446655440000",
        }
        with TestClient(app) as client:
            response_1 = client.post("/todos", json=payload)
            response_1_get = client.get("/todos")
            response_2 = client.post("/todos", json=payload)
            response_2_get = client.get("/todos")

        expected = {
            "id": 1,
            "content": "核对物料表",
            "deadline": "2027-03-01",
            "status": "未完成",
        }
        self.assertEqual(response_1.status_code, 201)
        self.assertEqual(response_2.status_code, 201)
        self.assertEqual(response_1_get.status_code, 200)
        self.assertEqual(response_2_get.status_code, 200)
        self.assertEqual(response_1_get.json(), [expected])
        self.assertEqual(response_2_get.json(), [expected])
        self.assertEqual(response_1.json(), expected)
        self.assertEqual(response_2.json(), expected)

    def test_add_twice_with_request_id_and_different_content(self):
        payload_1 = {
            "content": "核对物料表",
            "deadline": "2027-03-01",
            "request_id": "550e8400-e29b-41d4-a716-446655440000",
        }
        payload_2 = {**payload_1, "content": "修改设计图"}
        with TestClient(app) as client:
            response_1 = client.post("/todos", json=payload_1)
            response_1_get = client.get("/todos")
            response_2 = client.post("/todos", json=payload_2)
            response_2_get = client.get("/todos")

        expected = {
            "id": 1,
            "content": "核对物料表",
            "deadline": "2027-03-01",
            "status": "未完成",
        }
        self.assertEqual(response_1.status_code, 201)
        self.assertEqual(response_2.status_code, 409)
        self.assertEqual(response_1_get.status_code, 200)
        self.assertEqual(response_2_get.status_code, 200)
        self.assertEqual(response_1_get.json(), [expected])
        self.assertEqual(response_2_get.json(), [expected])
        self.assertEqual(response_1.json(), expected)

    def _get_request_records(self):
        conn = database.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                """
                SELECT request_id, content, deadline, todo_id
                FROM request_todos
                """
            )
            return [dict(row) for row in cursor.fetchall()]
        finally:
            cursor.close()
            conn.close()

    def test_retry_with_surrounding_spaces(self):
        payload = {
            "content": "核对物料表",
            "deadline": "2027-03-01",
            "request_id": "550e8400-e29b-41d4-a716-446655440000",
        }
        retry_payload = {**payload, "content": " 核对物料表 "}

        with TestClient(app) as client:
            response_1 = client.post("/todos", json=payload)
            response_1_get = client.get("/todos")
            records_after_create = self._get_request_records()
            response_2 = client.post("/todos", json=retry_payload)
            response_2_get = client.get("/todos")
            records_after_retry = self._get_request_records()

        expected = {
            "id": 1,
            "content": "核对物料表",
            "deadline": "2027-03-01",
            "status": "未完成",
        }
        expected_records = [{**payload, "todo_id": 1}]

        self.assertEqual(response_1.status_code, 201)
        self.assertEqual(response_2.status_code, 201)
        self.assertEqual(response_1_get.status_code, 200)
        self.assertEqual(response_2_get.status_code, 200)
        self.assertEqual(response_1_get.json(), [expected])
        self.assertEqual(response_2_get.json(), [expected])
        self.assertEqual(response_1.json(), expected)
        self.assertEqual(response_2.json(), expected)
        self.assertEqual(records_after_create, expected_records)
        self.assertEqual(records_after_retry, expected_records)

    def test_retry_first_request_after_second_request_with_same_content(self):
        payload_a = {
            "content": "核对物料表",
            "deadline": "2027-03-01",
            "request_id": "550e8400-e29b-41d4-a716-446655440000",
        }
        payload_b = {**payload_a, "request_id": "550e8400-e29b-41d4-a716-446655440001"}

        with TestClient(app) as client:
            response_1 = client.post("/todos", json=payload_a)
            response_1_get = client.get("/todos")
            records_1 = self._get_request_records()
            response_2 = client.post("/todos", json=payload_b)
            response_2_get = client.get("/todos")
            records_2 = self._get_request_records()
            response_3 = client.post("/todos", json=payload_a)
            response_3_get = client.get("/todos")
            records_3 = self._get_request_records()

        expected_1 = {
            "id": 1,
            "content": "核对物料表",
            "deadline": "2027-03-01",
            "status": "未完成",
        }
        expected_2 = {**expected_1, "id": 2}
        expected_records_1 = [{**payload_a, "todo_id": 1}]
        expected_records_2 = [
            {**payload_a, "todo_id": 1},
            {**payload_b, "todo_id": 2},
        ]

        self.assertEqual(response_1.status_code, 201)
        self.assertEqual(response_2.status_code, 201)
        self.assertEqual(response_3.status_code, 201)
        self.assertEqual(response_1_get.status_code, 200)
        self.assertEqual(response_2_get.status_code, 200)
        self.assertEqual(response_3_get.status_code, 200)
        self.assertEqual(response_1_get.json(), [expected_1])
        self.assertCountEqual(response_2_get.json(), [expected_1, expected_2])
        self.assertCountEqual(response_3_get.json(), [expected_1, expected_2])
        self.assertEqual(response_1.json(), expected_1)
        self.assertEqual(response_2.json(), expected_2)
        self.assertEqual(response_3.json(), expected_1)
        self.assertEqual(records_1, expected_records_1)
        self.assertCountEqual(records_2, expected_records_2)
        self.assertCountEqual(records_3, expected_records_2)

    def test_chat_returns_502_and_preserves_todo_after_model_timeout(self):
        arguments = json.dumps({
            "content": "核对物料表",
            "deadline": "2027-03-01"
        })

        tool_call = SimpleNamespace(
            id="call_001",
            function=SimpleNamespace(
                name="add_todo",
                arguments=arguments
            )
        )

        message = SimpleNamespace(tool_calls=[tool_call])
        first_response = SimpleNamespace(
            choices=[SimpleNamespace(message=message)]
        )

        with patch("web_api.create_client") as fake_create_client:
            model = fake_create_client.return_value.chat.completions.create
            model.side_effect = [
                first_response,
                TimeoutError("模拟第二次模型请求超时"),
            ]

            with TestClient(app) as client:
                response = client.post("/chat", json={"question": "添加待办"})

        expected = {
            "content": "核对物料表",
            "deadline": "2027-03-01",
            "status": "未完成",
            "id": 1,
        }

        data = response.json()

        self.assertEqual(response.status_code, 502)
        self.assertIs(data["todos_changed"], True)
        self.assertEqual(data["detail"], "模型请求失败，请稍后再试。")
        self.assertEqual(fake_create_client.call_count, 1)
        self.assertEqual(model.call_count, 2)
        self.assertEqual(database.get_todos(), [expected])
        self.assertEqual(self._get_request_records(), [])

    def test_chat_returns_502_when_first_model_request_times_out(self):
        with patch("web_api.create_client") as fake_create_client:
            model = fake_create_client.return_value.chat.completions.create
            model.side_effect = TimeoutError("模拟首次模型请求超时")

            with TestClient(app) as client:
                response = client.post("/chat", json={"question": "添加待办"})

        data = response.json()

        self.assertEqual(response.status_code, 502)
        self.assertIs(data["todos_changed"], False)
        self.assertEqual(data["detail"], "模型请求失败，请稍后再试。")
        self.assertEqual(fake_create_client.call_count, 1)
        self.assertEqual(model.call_count, 1)
        self.assertEqual(database.get_todos(), [])
        self.assertEqual(self._get_request_records(), [])

    def test_chat_returns_503_when_api_key_is_missing(self):
        with patch.dict(os.environ):
            os.environ.pop("DEEPSEEK_API_KEY", None)

            with TestClient(app) as client:
                response = client.post("/chat", json={"question": "添加待办"})

        data = response.json()

        self.assertEqual(response.status_code, 503)
        self.assertEqual(data["detail"], "聊天服务未配置")