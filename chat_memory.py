import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path


DB_PATH = Path("chat_memory.db")
USER_ID = "local_user"
PROJECT_NAMES = ["Phoenix", "Titan", "Aurora", "Iron-Clad", "Velocity", "Zenith", "Nebula", "Helios"]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect():
    return sqlite3.connect(DB_PATH)


def init_chat_store():
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS ChatSessions (
                chat_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS ChatMessages (
                message_id TEXT PRIMARY KEY,
                chat_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(chat_id) REFERENCES ChatSessions(chat_id)
            );

            CREATE TABLE IF NOT EXISTS SemanticMemories (
                memory_id TEXT PRIMARY KEY,
                chat_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(chat_id) REFERENCES ChatSessions(chat_id)
            );
            """
        )


def create_chat(title: str = "New chat") -> str:
    chat_id = f"chat_{uuid.uuid4().hex[:10]}"
    now = _now_iso()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO ChatSessions VALUES (?, ?, ?, ?, ?)",
            (chat_id, USER_ID, title, now, now),
        )
    return chat_id


def clear_all_history():
    with _connect() as conn:
        conn.execute("DELETE FROM SemanticMemories")
        conn.execute("DELETE FROM ChatMessages")
        conn.execute("DELETE FROM ChatSessions")


def list_recent_chats(limit: int = 3):
    with _connect() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT chat_id, title, created_at, updated_at
            FROM ChatSessions
            WHERE user_id = ?
              AND EXISTS (
                  SELECT 1
                  FROM ChatMessages
                  WHERE ChatMessages.chat_id = ChatSessions.chat_id
              )
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (USER_ID, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def get_messages(chat_id: str):
    with _connect() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT role, content
            FROM ChatMessages
            WHERE chat_id = ?
            ORDER BY created_at ASC
            """,
            (chat_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def add_message(chat_id: str, role: str, content: str):
    now = _now_iso()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO ChatMessages VALUES (?, ?, ?, ?, ?)",
            (f"msg_{uuid.uuid4().hex}", chat_id, role, content, now),
        )
        conn.execute(
            "UPDATE ChatSessions SET updated_at = ? WHERE chat_id = ?",
            (now, chat_id),
        )


def update_chat_title(chat_id: str, prompt: str):
    title = re.sub(r"\s+", " ", prompt).strip()[:60] or "New chat"
    with _connect() as conn:
        current = conn.execute(
            "SELECT title FROM ChatSessions WHERE chat_id = ?",
            (chat_id,),
        ).fetchone()
        if current and current[0] == "New chat":
            conn.execute(
                "UPDATE ChatSessions SET title = ? WHERE chat_id = ?",
                (title, chat_id),
            )


def remember_turn(chat_id: str, user_message: str, assistant_message: str):
    summary = _summarize_memory(user_message, assistant_message)
    if not summary:
        return

    with _connect() as conn:
        conn.execute(
            "INSERT INTO SemanticMemories VALUES (?, ?, ?, ?, ?)",
            (f"mem_{uuid.uuid4().hex}", chat_id, USER_ID, summary, _now_iso()),
        )


def retrieve_memory_context(chat_id: str, query: str, limit: int = 5) -> str:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT content
            FROM SemanticMemories
            WHERE chat_id = ? AND user_id = ?
            ORDER BY created_at DESC
            LIMIT 20
            """,
            (chat_id, USER_ID),
        ).fetchall()
        recent_messages = conn.execute(
            """
            SELECT role, content
            FROM ChatMessages
            WHERE chat_id = ?
            ORDER BY created_at DESC
            LIMIT 6
            """,
            (chat_id,),
        ).fetchall()

    query_terms = _keywords(query)
    ranked = []
    for (content,) in rows:
        score = len(query_terms.intersection(_keywords(content)))
        ranked.append((score, content))

    selected = [content for score, content in sorted(ranked, reverse=True) if score > 0][:limit]
    if not selected:
        selected = [content for _, content in ranked[: min(limit, 3)]]

    context = []
    current_project = _current_project_from_messages(query, recent_messages)
    if current_project:
        context.append(f"- Current project context: {current_project}")

    context.extend(f"- {content}" for content in selected)
    return "\n".join(context)


def _summarize_memory(user_message: str, assistant_message: str) -> str:
    user = re.sub(r"\s+", " ", user_message).strip()
    answer = re.sub(r"\s+", " ", assistant_message).strip()
    if not user or not answer:
        return ""
    return f"User asked: {user[:180]} | Answer covered: {answer[:300]}"


def _keywords(text: str):
    return {
        token
        for token in re.findall(r"[A-Za-z][A-Za-z0-9-]{2,}", text.lower())
        if token not in {"the", "and", "for", "with", "that", "this", "what", "who", "why", "how"}
    }


def _current_project_from_messages(query: str, messages) -> str:
    query_l = query.lower()
    explicit = _last_project_in_text(query)
    if explicit:
        return explicit

    if not any(phrase in query_l for phrase in ["this project", "the project", "it", "that project"]):
        return ""

    user_messages = [content for role, content in messages if role == "user"]
    assistant_messages = [content for role, content in messages if role != "user"]

    for message in user_messages + assistant_messages:
        project = _last_project_in_text(message)
        if project:
            return project
    return ""


def _last_project_in_text(text: str) -> str:
    matches = []
    for project in PROJECT_NAMES:
        for match in re.finditer(rf"\b(?:project\s+)?{re.escape(project)}\b", text, flags=re.IGNORECASE):
            matches.append((match.start(), project))
    if not matches:
        return ""
    return sorted(matches)[-1][1]
