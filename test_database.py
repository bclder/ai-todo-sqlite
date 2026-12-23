import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, current_thread
from unittest.mock import patch
from uuid import UUID

import database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        temp_dir = TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.addCleanup(setattr, database, "DATA_FILE", database.DATA_FILE)
        database.DATA_FILE = Path(temp_dir.name) / "test_todos.db"
        database.create_database()

    def test_deadline_is_normalized_on_add_and_update(self):
        todo = database.add_todo("日期测试", "2026-9-4")
        self.assertEqual(todo["deadline"], "2026-09-04")
        self.assertEqual(database.get_todo(todo["id"])["deadline"], "2026-09-04")
        updated = database.update_todo(todo["id"], "日期测试", "2026-1-2")
        self.assertEqual(updated["deadline"], "2026-01-02")
        self.assertEqual(database.get_todo(todo["id"])["deadline"], "2026-01-02")

    def test_get_overdue_todos_filters_and_sorts(self):
        later = database.add_todo("昨天", "2026-09-23")
        earlier = database.add_todo("更早", "2026-08-31")
        database.add_todo("今天", "2026-09-24")
        database.add_todo("明天", "2026-09-25")
        completed = database.add_todo("已完成", "2026-08-01")
        database.complete_todo(completed["id"])
        with patch("database.date") as fake_date:
            fake_date.today.return_value = date(2026, 9, 24)
            self.assertEqual(database.get_overdue_todos(), [earlier, later])

    def test_get_overdue_todos_with_no_matches(self):
        with patch("database.date") as fake_date:
            fake_date.today.return_value = date(2026, 9, 24)
            self.assertEqual(database.get_overdue_todos(), [])
            database.add_todo("今天", "2026-09-24")
            database.add_todo("未来", "2026-10-01")
            completed = database.add_todo("已完成", "2026-09-01")
            database.complete_todo(completed["id"])
            self.assertEqual(database.get_overdue_todos(), [])

    def test_get_overdue_todos_reads_today_each_time(self):
        todo = database.add_todo("今天到期", "2026-09-24")
        with patch("database.date") as fake_date:
            fake_date.today.side_effect = [date(2026, 9, 24), date(2026, 9, 25)]
            self.assertEqual(database.get_overdue_todos(), [])
            self.assertEqual(database.get_overdue_todos(), [todo])

    def test_get_overdue_todos_preserves_legacy_dates(self):
        conn = database.get_connection()
        try:
            conn.executemany(
                "INSERT INTO todos (content, status, deadline) VALUES (?, ?, ?)",
                [
                    ("九月", "未完成", "2026-9-4"),
                    ("十月", "未完成", "2026-10-1"),
                    ("二月", "未完成", "2026-2-3"),
                    ("今天", "未完成", "2026-10-2"),
                    ("未来", "未完成", "2026-11-1"),
                    ("已完成", "已完成", "2026-1-1"),
                ],
            )
            conn.commit()
        finally:
            conn.close()
        before = database.get_todos()
        with patch("database.date") as fake_date:
            fake_date.today.return_value = date(2026, 10, 2)
            self.assertEqual(
                database.get_overdue_todos(), [before[2], before[0], before[1]]
            )
        self.assertEqual(database.get_todos(), before)

    def test_get_todos_with_optional_status(self):
        pending = database.add_todo("未完成任务", "2026-12-31")
        completed = database.add_todo("已完成任务", "2026-10-01")
        completed = database.complete_todo(completed["id"])

        self.assertEqual(database.get_todos(), [pending, completed])
        self.assertEqual(database.get_todos(None), [pending, completed])
        self.assertEqual(database.get_todos("未完成"), [pending])
        self.assertEqual(database.get_todos("已完成"), [completed])

    def test_get_todos_with_no_matching_status(self):
        todo = database.add_todo("任务", "2026-12-31")
        self.assertEqual(database.get_todos("已完成"), [])
        database.complete_todo(todo["id"])
        self.assertEqual(database.get_todos("未完成"), [])

    def test_get_todos_with_invalid_status(self):
        for status in ("", "全部", " 已完成 ", 0, True, [], {}):
            with self.subTest(status=status):
                with self.assertRaises(ValueError) as context:
                    database.get_todos(status)
                self.assertEqual(str(context.exception), "状态必须是已完成或未完成")

    def test_add_and_get_todo(self):
        added = database.add_todo(
            "自动化测试",
            "2026-12-31"
        )
        

        found = database.get_todo(added["id"])

        self.assertEqual(found["content"], "自动化测试")
        self.assertEqual(found["status"], "未完成")
        self.assertEqual(found["deadline"], "2026-12-31")
        
    def test_complete_todo(self):
        added = database.add_todo(
            "完成状态测试",
            "2026-12-31"
        )

        completed = database.complete_todo(added["id"])

        self.assertEqual(completed["id"], added["id"])
        self.assertEqual(completed["status"], "已完成")

    def test_update_todo(self):
        added = database.add_todo(
            "修改前内容",
            "2026-12-30"
        )

        updated = database.update_todo(
            added["id"],
            "修改后内容",
            "2026-12-31"
        )

        self.assertEqual(updated["id"], added["id"])
        self.assertEqual(updated["content"], "修改后内容")
        self.assertEqual(updated["deadline"], "2026-12-31")
        self.assertEqual(updated["status"], "未完成")

    def test_delete_todo(self):
        added = database.add_todo(
            "删除测试",
            "2026-12-31"
        )

        deleted = database.delete_todo(added["id"])
        found = database.get_todo(added["id"])

        self.assertEqual(deleted, added)
        self.assertIsNone(found)
        
    def test_add_todo_with_invalid_deadline(self):
        with self.assertRaises(ValueError):
            database.add_todo(
                "无效日期测试",
                "2026-02-30"
            )  

        todos = database.get_todos()
        self.assertEqual(todos, [])

    def test_get_nonexistent_todo(self):
        result = database.get_todo(999)

        self.assertIsNone(result)
    def test_complete_nonexistent_todo(self):
        with self.assertRaises(ValueError) as context:
            database.complete_todo(999)

        self.assertEqual(
            str(context.exception),
            "待办编号不存在"
        )
    def test_delete_nonexistent_todo(self):
        with self.assertRaises(ValueError) as context:
            database.delete_todo(999)
        self.assertEqual(
           str(context.exception),
            "待办编号不存在"
        )

    def test_update_nonexistent_todo(self):
        with self.assertRaises(ValueError) as context:
            database.update_todo(
                999,
                "不存在的待办",
                "2026-12-31"
            )
        self.assertEqual(
           str(context.exception),
            "待办编号不存在"
        )
    def test_complete_already_completed_todo(self):
        added = database.add_todo(
            "自动化测试",
            "2026-12-31"
        )
        database.complete_todo(added["id"])
        with self.assertRaises(ValueError) as context:
            database.complete_todo(added["id"])
        self.assertEqual(
           str(context.exception),
            "该待办已经完成"
        )
    def test_get_pending_todos(self):
        later = database.add_todo(
            "较晚任务",
            "2026-12-31"
        )
        earlier = database.add_todo(
            "较早任务",
            "2026-10-01"
        )
        completed = database.add_todo(
            "已完成任务",
            "2026-09-01"
        )

        database.complete_todo(completed["id"])

        pending = database.get_pending_todos()

        self.assertEqual(len(pending), 2)
        self.assertEqual(pending[0]["id"], earlier["id"])
        self.assertEqual(pending[1]["id"], later["id"])
    def test_add_todo_with_blank_content(self):
        with self.assertRaises(ValueError) as context:
            database.add_todo(
                " ",
                "2026-12-31"
            )
        self.assertEqual(
            str(context.exception),
            "待办内容不能为空"
        )
        self.assertEqual(
            database.get_todos(),
             []
        )
    def test_get_todo_with_invalid_ids(self):
        invalid_ids = ["abc", 0, -1, None]

        for todo_id in invalid_ids:
            with self.subTest(todo_id=todo_id):
                with self.assertRaises(ValueError) as context:
                    database.get_todo(todo_id)

                self.assertEqual(
                    str(context.exception),
                    "待办编号必须是正整数"
                )
    def test_update_todo_with_blank_content(self):
        todo = database.add_todo(
            "原始内容",
            "2026-12-31"
        )

        with self.assertRaises(ValueError) as context:
            database.update_todo(
                todo["id"],
                "   ",
                "2026-12-31"
            )

        self.assertEqual(
            str(context.exception),
            "待办内容不能为空"
        )

        unchanged_todo = database.get_todo(todo["id"])
        self.assertEqual(
            unchanged_todo["content"],
            "原始内容"
        )
    def test_add_todo_with_invalid_deadline_types(self):
        invalid_deadlines = [None, 20261231]

        for deadline in invalid_deadlines:
            with self.subTest(deadline=deadline):
                with self.assertRaises(ValueError) as context:
                    database.add_todo(
                        "测试内容",
                        deadline
                    )

                self.assertEqual(
                    str(context.exception),
                    "截止日期必须是有效的YYYY-MM-DD格式"
                )
    def test_update_todo_with_invalid_id(self):
        with self.assertRaises(ValueError) as context:
            database.update_todo(
                "abc",
                "更新后的内容",
                "2026-12-31"
            )

        self.assertEqual(
            str(context.exception),
            "待办编号必须是正整数"
        )
    def test_update_todo_with_invalid_deadline_type(self):
        todo = database.add_todo(
            "原始内容",
            "2026-12-31"
        )

        with self.assertRaises(ValueError) as context:
            database.update_todo(
                todo["id"],
                "更新后的内容",
                None
            )

        self.assertEqual(
            str(context.exception),
            "截止日期必须是有效的YYYY-MM-DD格式"
        )

        unchanged_todo = database.get_todo(todo["id"])
        self.assertEqual(
            unchanged_todo["content"],
            "原始内容"
        )
    def test_search_todos_by_keyword(self):
        database.add_todo(
            "学习 Python",
            "2026-12-01"
        )
        database.add_todo(
            "购买牛奶",
            "2026-12-02"
        )
        database.add_todo(
            "复习 Python 测试",
            "2026-12-03"
        )

        results = database.search_todos("Python")

        self.assertEqual(len(results), 2)
        self.assertEqual(
            [todo["content"] for todo in results],
            ["学习 Python", "复习 Python 测试"]
        )
    def test_search_todos_by_keyword(self):
        database.add_todo(
            "学习 Python",
            "2026-12-01"
        )
        database.add_todo(
            "购买牛奶",
            "2026-12-02"
        )
        database.add_todo(
            "复习 Python 测试",
            "2026-12-03"
        )

        results = database.search_todos("Python")

        self.assertEqual(len(results), 2)
        self.assertEqual(
            [todo["content"] for todo in results],
            ["学习 Python", "复习 Python 测试"]
        )
    def test_search_todos_with_no_match(self):
        database.add_todo("购买牛奶", "2026-12-01")

        results = database.search_todos("Python")

        self.assertEqual(results, [])
    def test_search_todos_with_invalid_keywords(self):
        invalid_keywords = ["", "   ", None, 123]

        for keyword in invalid_keywords:
            with self.subTest(keyword=keyword):
                with self.assertRaises(ValueError) as context:
                    database.search_todos(keyword)

                self.assertEqual(
                    str(context.exception),
                    "搜索关键词不能为空"
                )
    def test_search_todos_with_percent_sign(self):
        database.add_todo("完成进度达到50%", "2026-12-01")
        database.add_todo("购买牛奶", "2026-12-02")

        results = database.search_todos("%")

        self.assertEqual(
            [todo["content"] for todo in results],
            ["完成进度达到50%"]
        )
    def test_get_todo_stats(self):
        database.add_todo("学习 Python", "2026-12-01")
        database.add_todo("购买牛奶", "2026-12-02")
        database.add_todo("复习 Python 测试", "2026-12-03")
        database.complete_todo(1)

        self.assertEqual(
            database.get_todo_stats(),
            {"total": 3, "pending": 2, "completed": 1}
        )

    def test_get_todo_stats_with_no_todos(self):
        self.assertEqual(
            database.get_todo_stats(),
            {"total": 0, "pending": 0, "completed": 0}
        )

    def _get_request_records(self):
        with closing(database.get_connection()) as conn, closing(conn.cursor()) as cursor:
            cursor.execute(
                """
                SELECT request_id, content, deadline, todo_id
                FROM request_todos
                """
            )
            return [dict(row) for row in cursor.fetchall()]

    def test_add_todo_rollback(self):
        with closing(database.get_connection()) as conn, closing(conn.cursor()) as cursor:
            cursor.execute(
                """
                CREATE TRIGGER block_writes
                BEFORE INSERT ON request_todos
                BEGIN
                    SELECT RAISE(ABORT, 'Writes are blocked.');
                END;
                """
            )
            conn.commit()

        request_id = UUID("550e8400-e29b-41d4-a716-446655440001")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Writes are blocked"):
            database.add_todo("日期测试", "2026-9-4", request_id)
        self.assertEqual(database.get_todos(), [])
        self.assertEqual(self._get_request_records(), [])

    def _run_concurrent_adds(self, deadline_a):
        request_id = UUID("550e8400-e29b-41d4-a716-446655440001")
        thread_b = current_thread()
        a_ready = Event()
        b_committed = Event()
        original_get_connection = database.get_connection

        class CursorWrapper:
            def __init__(self, cursor):
                self.cursor = cursor

            def execute(self, sql, params=()):
                # A 查不到请求记录后停在首次写入前，让 B 先提交。
                if current_thread() is not thread_b and "INSERT INTO todos" in sql:
                    a_ready.set()
                    if not b_committed.wait(timeout=5):
                        raise TimeoutError("请求 A 等待请求 B 提交超时")
                return self.cursor.execute(sql, params)

            def __getattr__(self, name):
                return getattr(self.cursor, name)

        class ConnectionWrapper:
            def __init__(self):
                self.conn = original_get_connection()

            def cursor(self):
                return CursorWrapper(self.conn.cursor())

            def commit(self):
                self.conn.commit()
                if current_thread() is thread_b:
                    b_committed.set()

            def __getattr__(self, name):
                return getattr(self.conn, name)

        with patch("database.get_connection", new=ConnectionWrapper):
            with ThreadPoolExecutor(max_workers=1) as executor:
                future_a = executor.submit(database.add_todo, "测试", deadline_a, request_id)
                # A 提前退出时也唤醒主线程，避免超时掩盖原始异常。
                future_a.add_done_callback(lambda _: a_ready.set())
                if not a_ready.wait(timeout=5):
                    raise TimeoutError("请求 B 等待请求 A 准备就绪超时")
                if future_a.done():
                    future_a.result()
                    self.fail("请求 A 未等待请求 B 提交就已返回")
                result_b = database.add_todo("测试", "2026-02-15", request_id)

        return future_a, result_b

    def _assert_only_request_b_persisted(self, result_b):
        expected = {
            "id": 1,
            "content": "测试",
            "status": "未完成",
            "deadline": "2026-02-15",
        }
        self.assertEqual(result_b, expected)
        self.assertEqual(database.get_todos(), [expected])
        expected_request = {
            "request_id": "550e8400-e29b-41d4-a716-446655440001",
            "content": "测试",
            "deadline": "2026-02-15",
            "todo_id": 1,
        }
        self.assertEqual(self._get_request_records(), [expected_request])

    def test_concurrent_request_id_with_same_parameters_creates_one_todo(self):
        future_a, result_b = self._run_concurrent_adds(deadline_a="2026-02-15")
        self.assertEqual(future_a.result(), result_b)
        self._assert_only_request_b_persisted(result_b)

    def test_concurrent_request_id_with_different_deadlines(self):
        future_a, result_b = self._run_concurrent_adds(deadline_a="2026-02-16")
        with self.assertRaises(database.RequestIdConflictError):
            future_a.result()
        self._assert_only_request_b_persisted(result_b)


if __name__ == "__main__":
    unittest.main()
