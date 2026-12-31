import sqlite3
import os
from pathlib import Path
from datetime import date, datetime


class RequestIdConflictError(Exception):
    pass


DATA_FILE = Path(os.getenv("TODO_DB_PATH", Path(__file__).with_name("todos.db")))
def _validate_content(content):
    if not isinstance(content, str) or not content.strip():
        raise ValueError("待办内容不能为空")
    return content.strip()
def _validate_todo_id(todo_id):
    if (
        isinstance(todo_id, bool)
        or not isinstance(todo_id, int)
        or todo_id <= 0
    ):
        raise ValueError("待办编号必须是正整数")

    return todo_id
def _validate_deadline(deadline):
    if not isinstance(deadline, str):
        raise ValueError("截止日期必须是有效的YYYY-MM-DD格式")

    try:
        parsed_deadline = datetime.strptime(deadline, "%Y-%m-%d")
    except ValueError:
        raise ValueError("截止日期必须是有效的YYYY-MM-DD格式")

    return parsed_deadline.date().isoformat()
def get_connection():
    conn = sqlite3.connect(DATA_FILE)
    conn.row_factory = sqlite3.Row
    return conn
def create_database():
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
        """
            CREATE TABLE IF NOT EXISTS todos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            status TEXT NOT NULL,
            deadline TEXT NOT NULL
            )
        """
        )
        cursor.execute(
        """
            CREATE TABLE IF NOT EXISTS request_todos (
            request_id TEXT NOT NULL UNIQUE,
            content TEXT NOT NULL,
            deadline TEXT NOT NULL,
            todo_id INTEGER NOT NULL
            )
        """
        )
        conn.commit()
        
    except Exception:
        conn.rollback()
        raise
    
    finally:
        cursor.close()
        conn.close()


def _get_existing_request(cursor, request_id, content, deadline):
    cursor.execute(
        """
        SELECT content, deadline, todo_id
        FROM request_todos
        WHERE request_id = ?
        """,
        (request_id,)
    )
    row = cursor.fetchone()
    if row is None:
        return None
    if row["content"] != content or row["deadline"] != deadline:
        raise RequestIdConflictError("请求不一致")
    return {
        "id": row["todo_id"],
        "content": row["content"],
        "status": "未完成",
        "deadline": row["deadline"],
    }


def add_todo(content, deadline, request_id=None):
    content = _validate_content(content)
    deadline = _validate_deadline(deadline)
    conn = get_connection()
    cursor = conn.cursor()
    try:
        if request_id is not None:
            request_id = str(request_id)
            result = _get_existing_request(cursor, request_id, content, deadline)
            if result is not None:
                return result
        cursor.execute(
            """
            INSERT INTO todos (content, status, deadline)
            VALUES (?, ?, ?)
            """,
            (content, "未完成", deadline)
        )
        todo_id = cursor.lastrowid
        if request_id is not None:
            cursor.execute(
                """
                INSERT INTO request_todos (request_id, content, deadline, todo_id)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(request_id) DO NOTHING
                """,
                (request_id, content, deadline, todo_id)
            )
            if cursor.rowcount == 0:
                # 其他请求已占用该编号，先撤销本次新增的待办，再读取首次结果。
                conn.rollback()
                result = _get_existing_request(cursor, request_id, content, deadline)
                if result is None:
                    raise RuntimeError("请求冲突后未找到对应记录")
                return result
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()
    
    return {
        "id": todo_id,
        "content": content,
        "status": "未完成",
        "deadline": deadline
    }

def get_todos(status=None):
    if status is not None and status not in ("已完成", "未完成"):
        raise ValueError("状态必须是已完成或未完成")

    conn = get_connection()
    cursor = conn.cursor()
    try:
        query = """
            SELECT id, content, status, deadline
            FROM todos
            """
        parameters = ()
        if status is not None:
            query += " WHERE status = ?"
            parameters = (status,)
        cursor.execute(query, parameters)
        rows = cursor.fetchall()
        result = [dict(row) for row in rows]
    finally:
        cursor.close()
        conn.close()
    return result

def get_overdue_todos():
    today = date.today()
    overdue = []
    for todo in get_todos("未完成"):
        deadline = datetime.strptime(todo["deadline"], "%Y-%m-%d").date()
        if deadline < today:
            overdue.append((deadline, todo))
    overdue.sort(key=lambda item: item[0])
    return [todo for deadline, todo in overdue]


def get_todo(todo_id):
    todo_id = _validate_todo_id(todo_id)
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            SELECT id, content, status, deadline
            FROM todos
            WHERE id = ?
            """,
            (todo_id,)
        )
        row = cursor.fetchone()
    finally:
        cursor.close()
        conn.close()
    if row is None:
        return None
    else:
        return dict(row)

def complete_todo(todo_id):
    todo = get_todo(todo_id)
    if todo is None:
        raise ValueError("待办编号不存在")
    if todo["status"] == "已完成":
        raise ValueError("该待办已经完成")
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            UPDATE todos
            SET status = ?
            WHERE id = ?
            """,
            ("已完成", todo_id)
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()
    return get_todo(todo_id)

def delete_todo(todo_id):
    deleted_todo = get_todo(todo_id)
    if deleted_todo is None:
        raise ValueError("待办编号不存在")
    
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            DELETE FROM todos
            WHERE id = ?
            """,
            (todo_id,)
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()
    return deleted_todo
def get_pending_todos():
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            SELECT id, content, status, deadline
            FROM todos
            WHERE status = ?
            ORDER BY deadline ASC
            """,
            ("未完成",)
        )
        rows = cursor.fetchall()
        result = [dict(row) for row in rows]
    finally:
        cursor.close()
        conn.close()
    return result
def update_todo(todo_id, content, deadline):
    todo_id = _validate_todo_id(todo_id)
    content = _validate_content(content)
    deadline = _validate_deadline(deadline)
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            UPDATE todos
            SET content = ?, deadline = ?
            WHERE id = ?
            """,
            (content, deadline, todo_id)
        )
        affected_rows = cursor.rowcount
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

    if affected_rows == 0:
        raise ValueError("待办编号不存在")

    return get_todo(todo_id)
def search_todos(keyword):
    if not isinstance(keyword, str) or not keyword.strip():
        raise ValueError("搜索关键词不能为空")
    keyword = keyword.strip()
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            SELECT id, content, status, deadline
            FROM todos
            WHERE instr(content, ?) > 0
            ORDER BY id ASC
            """,
            (keyword,)
        )
        rows = cursor.fetchall()
        result = [dict(row) for row in rows]
    finally:
        cursor.close()
        conn.close()
    return result

def get_todo_stats():
    completed = len(get_todos(status="已完成"))
    unfinished = len(get_todos(status="未完成"))
    return {
        "total": completed + unfinished,
        "pending": unfinished,
        "completed": completed
    }

if __name__ == "__main__":
    create_database()
    print("数据库初始化完成")
