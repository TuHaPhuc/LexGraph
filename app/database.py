"""
SQLite Database for Chat History
================================
Lưu trữ conversations, messages, users và admin settings
"""

import sqlite3
import json
import uuid
import hashlib
import hmac
import os
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field, asdict

# Database path
DB_PATH = Path(__file__).parent.parent / "data" / "chat_history.db"

# ==================== Simple password hashing (no bcrypt needed) ====================

def _hash_password(password: str, salt: str = None) -> str:
    """Hash password with PBKDF2-HMAC-SHA256"""
    if salt is None:
        salt = os.urandom(16).hex()
    key = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
    return f"{salt}${key.hex()}"

def _verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against stored hash"""
    try:
        salt, _ = stored_hash.split('$', 1)
        return hmac.compare_digest(_hash_password(password, salt), stored_hash)
    except (ValueError, AttributeError):
        return False


@dataclass
class User:
    """User account"""
    id: str
    username: str
    password_hash: str = ""
    role: str = "user"  # 'user' or 'admin'
    created_at: str = ""
    
    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop('password_hash', None)  # Never expose password hash
        return d


@dataclass
class Message:
    """Chat message"""
    id: str
    conversation_id: str
    role: str  # 'user' or 'assistant'
    content: str
    thinking: str = ""
    citations: List[Dict[str, Any]] = field(default_factory=list)
    reasoning_steps: List[Dict[str, Any]] = field(default_factory=list)
    confidence: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)
    web_search_results: List[Dict[str, Any]] = field(default_factory=list)
    web_citations: List[Dict[str, Any]] = field(default_factory=list)
    created_at: str = ""
    
    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Conversation:
    """Chat conversation"""
    id: str
    title: str
    strategy: str = "hybrid"  # local, hybrid, global
    user_id: str = ""
    created_at: str = ""
    updated_at: str = ""
    
    def to_dict(self) -> dict:
        return asdict(self)


class ChatDatabase:
    """SQLite database manager for chat history"""
    
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
    
    def _get_conn(self) -> sqlite3.Connection:
        """Get database connection"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn
    
    def _init_db(self):
        """Initialize database tables"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        # Users table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT DEFAULT 'user',
                created_at TEXT NOT NULL
            )
        """)
        
        # Conversations table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                strategy TEXT DEFAULT 'hybrid',
                user_id TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        
        # Messages table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                thinking TEXT DEFAULT '',
                citations TEXT DEFAULT '[]',
                reasoning_steps TEXT DEFAULT '[]',
                confidence REAL DEFAULT 0.0,
                metadata TEXT DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            )
        """)
        
        # Admin settings table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS admin_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        
        # Migration: add user_id column to existing conversations table
        try:
            cursor.execute("ALTER TABLE conversations ADD COLUMN user_id TEXT DEFAULT ''")
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        # Migration: add web_search_results column to messages table
        try:
            cursor.execute("ALTER TABLE messages ADD COLUMN web_citations TEXT DEFAULT '[]'")
            conn.commit()
        except sqlite3.OperationalError:
            pass  # Column already exists

        try:
            cursor.execute("ALTER TABLE messages ADD COLUMN web_search_results TEXT DEFAULT '[]'")
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        conn.commit()
        
        # Seed default admin user and settings
        self._seed_defaults(conn)
        conn.close()
    
    def _seed_defaults(self, conn):
        """Seed default admin user and admin settings"""
        cursor = conn.cursor()
        
        # Seed admin user (only if not exists)
        cursor.execute("SELECT id FROM users WHERE username = 'admin'")
        if not cursor.fetchone():
            admin_id = str(uuid.uuid4())
            now = datetime.now().isoformat()
            password_hash = _hash_password("admin123")
            cursor.execute(
                "INSERT INTO users (id, username, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)",
                (admin_id, "admin", password_hash, "admin", now)
            )
        
        # Seed default admin settings
        default_settings = {
            "model_planner": json.dumps({"provider": "gemini", "model": "gemini-2.5-flash-lite"}),
            "model_evaluator": json.dumps({"provider": "gemini", "model": "gemini-2.5-flash-lite"}),
            "model_generator": json.dumps({"provider": "gemini", "model": "gemini-3-pro-preview"}),
            "model_reflector": json.dumps({"provider": "gemini", "model": "gemini-2.5-flash-lite"}),
            "model_entity_selector": json.dumps({"provider": "gemini", "model": "gemini-2.5-flash-lite"}),
            "show_reasoning_steps": "true",
            "show_thinking": "true",
            # Web search settings
            "web_search_enabled": "false",
            "web_search_depth": "basic",
            "web_search_max_results": "5",
            "web_search_topic": "general",
            "web_search_time_range": "",
            "web_search_include_raw_content": "markdown",
            "web_search_include_images": "false",
            "web_search_include_answer": "false",
            "web_search_include_domains": "",
            "web_search_exclude_domains": "",
        }
        now = datetime.now().isoformat()
        for key, value in default_settings.items():
            cursor.execute(
                "INSERT OR IGNORE INTO admin_settings (key, value, updated_at) VALUES (?, ?, ?)",
                (key, value, now)
            )
        
        conn.commit()
    
    # ==================== Conversations ====================
    
    def create_conversation(self, title: str = "New Chat", strategy: str = "hybrid", user_id: str = "") -> Conversation:
        """Create a new conversation"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        now = datetime.now().isoformat()
        conv = Conversation(
            id=str(uuid.uuid4()),
            title=title,
            strategy=strategy,
            user_id=user_id,
            created_at=now,
            updated_at=now
        )
        
        cursor.execute("""
            INSERT INTO conversations (id, title, strategy, user_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (conv.id, conv.title, conv.strategy, conv.user_id, conv.created_at, conv.updated_at))
        
        conn.commit()
        conn.close()
        return conv
    
    def get_conversation(self, conv_id: str) -> Optional[Conversation]:
        """Get a conversation by ID"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return Conversation(**dict(row))
        return None
    
    def get_all_conversations(self) -> List[Conversation]:
        """Get all conversations ordered by updated_at desc"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM conversations ORDER BY updated_at DESC")
        rows = cursor.fetchall()
        conn.close()
        
        return [Conversation(**dict(row)) for row in rows]
    
    def get_conversations_by_user(self, user_id: str) -> List[Conversation]:
        """Get conversations for a specific user, ordered by updated_at desc"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM conversations WHERE user_id = ? ORDER BY updated_at DESC", (user_id,))
        rows = cursor.fetchall()
        conn.close()
        
        return [Conversation(**dict(row)) for row in rows]
    
    def clear_conversations_by_user(self, user_id: str) -> int:
        """Delete all conversations and messages for a specific user"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        # Get conversation IDs for this user
        cursor.execute("SELECT id FROM conversations WHERE user_id = ?", (user_id,))
        conv_ids = [row[0] for row in cursor.fetchall()]
        
        if conv_ids:
            placeholders = ','.join(['?' for _ in conv_ids])
            cursor.execute(f"DELETE FROM messages WHERE conversation_id IN ({placeholders})", conv_ids)
            cursor.execute(f"DELETE FROM conversations WHERE id IN ({placeholders})", conv_ids)
        
        conn.commit()
        count = len(conv_ids)
        conn.close()
        return count
    
    def update_conversation(self, conv_id: str, title: str = None, strategy: str = None) -> bool:
        """Update conversation title or strategy"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        updates = []
        params = []
        
        if title is not None:
            updates.append("title = ?")
            params.append(title)
        
        if strategy is not None:
            updates.append("strategy = ?")
            params.append(strategy)
        
        if not updates:
            return False
        
        updates.append("updated_at = ?")
        params.append(datetime.now().isoformat())
        params.append(conv_id)
        
        cursor.execute(f"""
            UPDATE conversations SET {', '.join(updates)} WHERE id = ?
        """, params)
        
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    
    def delete_conversation(self, conv_id: str) -> bool:
        """Delete a conversation and all its messages"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        # Delete messages first (foreign key)
        cursor.execute("DELETE FROM messages WHERE conversation_id = ?", (conv_id,))
        # Delete conversation
        cursor.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
        
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    
    def clear_all_conversations(self) -> int:
        """Delete all conversations and messages"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        cursor.execute("DELETE FROM messages")
        cursor.execute("DELETE FROM conversations")
        
        conn.commit()
        count = cursor.rowcount
        conn.close()
        return count
    
    # ==================== Messages ====================
    
    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        thinking: str = "",
        citations: List[Dict] = None,
        reasoning_steps: List[Dict] = None,
        confidence: float = 0.0,
        metadata: Dict = None,
        web_search_results: List[Dict] = None,
        web_citations: List[Dict] = None
    ) -> Message:
        """Add a message to a conversation"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        now = datetime.now().isoformat()
        msg = Message(
            id=str(uuid.uuid4()),
            conversation_id=conversation_id,
            role=role,
            content=content,
            thinking=thinking,
            citations=citations or [],
            reasoning_steps=reasoning_steps or [],
            confidence=confidence,
            metadata=metadata or {},
            created_at=now
        )
        
        cursor.execute("""
            INSERT INTO messages (id, conversation_id, role, content, thinking, citations, reasoning_steps, confidence, metadata, web_search_results, web_citations, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            msg.id,
            msg.conversation_id,
            msg.role,
            msg.content,
            msg.thinking,
            json.dumps(msg.citations, ensure_ascii=False),
            json.dumps(msg.reasoning_steps, ensure_ascii=False),
            msg.confidence,
            json.dumps(msg.metadata, ensure_ascii=False),
            json.dumps(web_search_results or [], ensure_ascii=False),
            json.dumps(web_citations or [], ensure_ascii=False),
            msg.created_at
        ))
        
        # Update conversation's updated_at
        cursor.execute("""
            UPDATE conversations SET updated_at = ? WHERE id = ?
        """, (now, conversation_id))
        
        conn.commit()
        conn.close()
        return msg
    
    def get_messages(self, conversation_id: str) -> List[Message]:
        """Get all messages in a conversation"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC
        """, (conversation_id,))
        rows = cursor.fetchall()
        conn.close()
        
        messages = []
        for row in rows:
            row_dict = dict(row)
            row_dict['citations'] = json.loads(row_dict.get('citations', '[]'))
            row_dict['reasoning_steps'] = json.loads(row_dict.get('reasoning_steps', '[]'))
            row_dict['metadata'] = json.loads(row_dict.get('metadata', '{}'))
            row_dict['web_search_results'] = json.loads(row_dict.get('web_search_results', '[]'))
            row_dict['web_citations'] = json.loads(row_dict.get('web_citations', '[]'))
            # Filter to only known Message fields
            valid_fields = {f.name for f in Message.__dataclass_fields__.values()}
            row_dict = {k: v for k, v in row_dict.items() if k in valid_fields}
            messages.append(Message(**row_dict))
        
        return messages
    
    def delete_message(self, message_id: str) -> bool:
        """Delete a specific message"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        cursor.execute("DELETE FROM messages WHERE id = ?", (message_id,))
        
        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    
    # ==================== Users ====================
    
    def create_user(self, username: str, password: str, role: str = "user") -> Optional[User]:
        """Create a new user. Returns None if username already exists."""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        # Check if username exists
        cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
        if cursor.fetchone():
            conn.close()
            return None
        
        now = datetime.now().isoformat()
        user = User(
            id=str(uuid.uuid4()),
            username=username,
            password_hash=_hash_password(password),
            role=role,
            created_at=now
        )
        
        cursor.execute(
            "INSERT INTO users (id, username, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)",
            (user.id, user.username, user.password_hash, user.role, user.created_at)
        )
        conn.commit()
        conn.close()
        return user
    
    def get_user_by_username(self, username: str) -> Optional[User]:
        """Get user by username"""
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return User(**dict(row))
        return None
    
    def get_user_by_id(self, user_id: str) -> Optional[User]:
        """Get user by ID"""
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return User(**dict(row))
        return None
    
    def verify_user(self, username: str, password: str) -> Optional[User]:
        """Verify username/password. Returns User if valid, None otherwise."""
        user = self.get_user_by_username(username)
        if user and _verify_password(password, user.password_hash):
            return user
        return None
    
    # ==================== Admin Settings ====================
    
    def get_all_settings(self) -> Dict[str, str]:
        """Get all admin settings as key-value dict"""
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT key, value FROM admin_settings")
        rows = cursor.fetchall()
        conn.close()
        return {row['key']: row['value'] for row in rows}
    
    def get_setting(self, key: str) -> Optional[str]:
        """Get a single setting value"""
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM admin_settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        conn.close()
        return row['value'] if row else None
    
    def update_settings(self, settings: Dict[str, str]) -> bool:
        """Update multiple settings at once"""
        conn = self._get_conn()
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        for key, value in settings.items():
            cursor.execute(
                "INSERT OR REPLACE INTO admin_settings (key, value, updated_at) VALUES (?, ?, ?)",
                (key, value, now)
            )
        conn.commit()
        conn.close()
        return True
    
    def get_display_settings(self) -> Dict[str, bool]:
        """Get display-related settings (public: no admin required)"""
        settings = self.get_all_settings()
        return {
            "show_reasoning_steps": settings.get("show_reasoning_steps", "true") == "true",
            "show_thinking": settings.get("show_thinking", "true") == "true",
        }
    
    def get_model_settings(self) -> Dict[str, Dict]:
        """Get model configuration for all pipeline steps.
        Returns dict with keys: planner, evaluator, generator, reflector, entity_selector
        """
        settings = self.get_all_settings()
        result = {}
        for key in ["model_planner", "model_evaluator", "model_generator", "model_reflector", "model_entity_selector"]:
            val = settings.get(key, '{}')
            step_name = key.replace("model_", "")  # "model_planner" -> "planner"
            try:
                result[step_name] = json.loads(val)
            except json.JSONDecodeError:
                result[step_name] = {"provider": "gemini", "model": val}
        return result
    
    def get_web_search_settings(self) -> Dict[str, Any]:
        """Get web search (Tavily) related settings"""
        settings = self.get_all_settings()
        
        # Parse comma-separated domain lists
        include_domains_raw = settings.get("web_search_include_domains", "").strip()
        exclude_domains_raw = settings.get("web_search_exclude_domains", "").strip()
        include_domains = [d.strip() for d in include_domains_raw.split(",") if d.strip()] if include_domains_raw else []
        exclude_domains = [d.strip() for d in exclude_domains_raw.split(",") if d.strip()] if exclude_domains_raw else []
        
        return {
            "enabled": settings.get("web_search_enabled", "false") == "true",
            "search_depth": settings.get("web_search_depth", "basic"),
            "max_results": int(settings.get("web_search_max_results", "5")),
            "topic": settings.get("web_search_topic", "general"),
            "time_range": settings.get("web_search_time_range", "") or None,
            "include_raw_content": settings.get("web_search_include_raw_content", "markdown"),
            "include_images": settings.get("web_search_include_images", "false") == "true",
            "include_answer": settings.get("web_search_include_answer", "false") == "true",
            "include_domains": include_domains,
            "exclude_domains": exclude_domains,
        }
    
    def get_custom_prompts(self) -> Dict[str, str]:
        """Get custom prompts for graph query.
        Returns empty string if not customized (uses defaults)."""
        settings = self.get_all_settings()
        return {
            "prompt_graph_query": settings.get("prompt_graph_query", ""),
        }


# Global database instance
db = ChatDatabase()
