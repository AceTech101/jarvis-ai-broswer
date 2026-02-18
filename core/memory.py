"""Jarvis Long-Term Memory — SQLite + ChromaDB."""

import json
import sqlite3
import logging
import time
from pathlib import Path

log = logging.getLogger(__name__)


class JarvisMemory:
    """Persistent memory system using SQLite for structured data and ChromaDB for semantic search."""

    def __init__(self, data_dir: str, openai_client=None):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.openai_client = openai_client

        # SQLite setup
        self.db_path = self.data_dir / "jarvis_memory.db"
        self._init_sqlite()

        # ChromaDB setup
        self.chroma_collection = None
        self._init_chroma()

    def _init_sqlite(self):
        """Initialize SQLite database with all tables."""
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                key TEXT NOT NULL UNIQUE,
                value TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_snippet TEXT NOT NULL,
                rating TEXT NOT NULL,
                timestamp TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS topics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL UNIQUE,
                count INTEGER DEFAULT 1,
                last_mentioned TEXT NOT NULL
            )
        """)
        conn.commit()
        conn.close()
        log.info("SQLite memory initialized at %s", self.db_path)

    def _init_chroma(self):
        """Initialize ChromaDB for semantic search."""
        try:
            import chromadb
            chroma_path = str(self.data_dir / "chroma")
            client = chromadb.PersistentClient(path=chroma_path)
            self.chroma_collection = client.get_or_create_collection(
                name="jarvis_memories",
                metadata={"hnsw:space": "cosine"},
            )
            log.info("ChromaDB initialized at %s", chroma_path)
        except Exception as e:
            log.warning("ChromaDB init failed (semantic search disabled): %s", e)
            self.chroma_collection = None

    def _get_embedding(self, text: str) -> list[float] | None:
        """Get embedding from OpenAI for semantic search."""
        if not self.openai_client:
            return None
        try:
            response = self.openai_client.embeddings.create(
                model="text-embedding-3-small",
                input=text,
            )
            return response.data[0].embedding
        except Exception as e:
            log.warning("Embedding failed: %s", e)
            return None

    def remember(self, category: str, key: str, value: str) -> dict:
        """Save a memory to both SQLite and ChromaDB."""
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute(
                """INSERT INTO memories (category, key, value, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(key) DO UPDATE SET value=?, category=?, updated_at=?""",
                (category, key, value, now, now, value, category, now),
            )
            conn.commit()
        finally:
            conn.close()

        # Also store in ChromaDB for semantic search
        if self.chroma_collection is not None:
            doc_text = f"{category}: {key} = {value}"
            embed_kwargs = {}
            embedding = self._get_embedding(doc_text)
            if embedding:
                embed_kwargs["embeddings"] = [embedding]
            self.chroma_collection.upsert(
                ids=[key],
                documents=[doc_text],
                metadatas=[{"category": category, "key": key, "value": value}],
                **embed_kwargs,
            )

        log.info("Remembered: [%s] %s = %s", category, key, value)
        return {"status": "saved", "category": category, "key": key}

    def recall(self, query: str) -> dict:
        """Search memory — tries exact SQLite match first, then semantic search."""
        results = []

        # 1. Exact key match in SQLite
        conn = sqlite3.connect(str(self.db_path))
        try:
            cursor = conn.execute(
                "SELECT category, key, value, updated_at FROM memories WHERE key LIKE ?",
                (f"%{query}%",),
            )
            for row in cursor.fetchall():
                results.append({
                    "category": row[0],
                    "key": row[1],
                    "value": row[2],
                    "updated_at": row[3],
                    "source": "exact",
                })
        finally:
            conn.close()

        # 2. Semantic search via ChromaDB
        if self.chroma_collection is not None and self.chroma_collection.count() > 0:
            try:
                query_kwargs = {"query_texts": [query], "n_results": min(5, self.chroma_collection.count())}
                embedding = self._get_embedding(query)
                if embedding:
                    query_kwargs = {"query_embeddings": [embedding], "n_results": min(5, self.chroma_collection.count())}
                chroma_results = self.chroma_collection.query(**query_kwargs)
                if chroma_results and chroma_results["metadatas"]:
                    for meta in chroma_results["metadatas"][0]:
                        if not any(r["key"] == meta["key"] for r in results):
                            results.append({
                                "category": meta.get("category", ""),
                                "key": meta["key"],
                                "value": meta.get("value", ""),
                                "source": "semantic",
                            })
            except Exception as e:
                log.warning("ChromaDB search failed: %s", e)

        if not results:
            return {"found": False, "message": f"No memories found for '{query}'"}

        return {"found": True, "memories": results}

    def forget(self, key: str) -> dict:
        """Remove a memory by key."""
        conn = sqlite3.connect(str(self.db_path))
        try:
            cursor = conn.execute("DELETE FROM memories WHERE key = ?", (key,))
            conn.commit()
            deleted = cursor.rowcount > 0
        finally:
            conn.close()

        if self.chroma_collection is not None:
            try:
                self.chroma_collection.delete(ids=[key])
            except Exception:
                pass

        if deleted:
            return {"status": "forgotten", "key": key}
        return {"status": "not_found", "key": key}

    def list_memories(self, category: str = None) -> dict:
        """List all stored memories, optionally filtered by category."""
        conn = sqlite3.connect(str(self.db_path))
        try:
            if category:
                cursor = conn.execute(
                    "SELECT category, key, value, updated_at FROM memories WHERE category = ? ORDER BY updated_at DESC",
                    (category,),
                )
            else:
                cursor = conn.execute(
                    "SELECT category, key, value, updated_at FROM memories ORDER BY updated_at DESC"
                )
            memories = [
                {"category": r[0], "key": r[1], "value": r[2], "updated_at": r[3]}
                for r in cursor.fetchall()
            ]
        finally:
            conn.close()
        return {"count": len(memories), "memories": memories}

    # --- Feedback System ---

    TOPIC_KEYWORDS = {
        "coding": ["code", "python", "javascript", "function", "bug", "api", "programming", "react", "html", "css", "git", "deploy", "server", "database", "sql"],
        "science": ["physics", "chemistry", "biology", "space", "quantum", "atom", "molecule", "theory", "experiment", "research"],
        "devices": ["lights", "printer", "dim", "bright", "device", "smart", "turn on", "turn off"],
        "creative": ["draw", "image", "generate", "design", "art", "write", "story", "poem", "music"],
        "personal": ["feel", "tired", "happy", "stressed", "birthday", "favorite", "hobby", "family", "friend"],
        "news": ["news", "latest", "happening", "today", "update", "politics", "world", "event"],
        "math": ["calculate", "math", "equation", "formula", "number", "percent", "average", "sum", "multiply"],
    }

    def save_feedback(self, message_snippet: str, rating: str) -> dict:
        """Save feedback on a Jarvis response."""
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        snippet = message_snippet[:200]
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute(
                "INSERT INTO feedback (message_snippet, rating, timestamp) VALUES (?, ?, ?)",
                (snippet, rating, now),
            )
            conn.commit()
        finally:
            conn.close()
        log.info("Feedback: %s on '%s...'", rating, snippet[:50])
        return {"status": "saved", "rating": rating}

    def get_feedback_summary(self) -> str:
        """Get a summary of recent feedback patterns."""
        conn = sqlite3.connect(str(self.db_path))
        try:
            cursor = conn.execute(
                "SELECT message_snippet, rating FROM feedback ORDER BY timestamp DESC LIMIT 20"
            )
            rows = cursor.fetchall()
        finally:
            conn.close()

        if not rows:
            return ""

        ups = [r[0] for r in rows if r[1] == "up"]
        downs = [r[0] for r in rows if r[1] == "down"]

        parts = []
        if ups:
            parts.append(f"Josh liked {len(ups)} of your recent responses.")
        if downs:
            parts.append(f"Josh disliked {len(downs)} of your recent responses. Adjust your style accordingly.")
        return " ".join(parts)

    def track_topic(self, message: str) -> None:
        """Categorize a message and track the topic."""
        msg_lower = message.lower()
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        matched = []
        for topic, keywords in self.TOPIC_KEYWORDS.items():
            if any(kw in msg_lower for kw in keywords):
                matched.append(topic)

        if not matched:
            matched = ["general"]

        conn = sqlite3.connect(str(self.db_path))
        try:
            for topic in matched:
                conn.execute(
                    """INSERT INTO topics (topic, count, last_mentioned)
                       VALUES (?, 1, ?)
                       ON CONFLICT(topic) DO UPDATE SET count = count + 1, last_mentioned = ?""",
                    (topic, now, now),
                )
            conn.commit()
        finally:
            conn.close()

    def get_topic_summary(self) -> str:
        """Get a summary of Josh's top conversation topics."""
        conn = sqlite3.connect(str(self.db_path))
        try:
            cursor = conn.execute(
                "SELECT topic, count FROM topics ORDER BY count DESC LIMIT 5"
            )
            rows = cursor.fetchall()
        finally:
            conn.close()

        if not rows:
            return ""

        total = sum(r[1] for r in rows)
        parts = [f"{r[0]} ({r[1]*100//total}%)" for r in rows]
        return "Josh's top interests: " + ", ".join(parts)

    def get_context_summary(self) -> str:
        """Build a context summary from memory, feedback, and topics for prompt injection."""
        sections = []

        # Recent memories (preferences and projects)
        conn = sqlite3.connect(str(self.db_path))
        try:
            cursor = conn.execute(
                "SELECT category, key, value FROM memories ORDER BY updated_at DESC LIMIT 10"
            )
            memories = cursor.fetchall()
        finally:
            conn.close()

        if memories:
            mem_lines = [f"- {r[0]}: {r[1]} = {r[2]}" for r in memories]
            sections.append("Known about Josh:\n" + "\n".join(mem_lines))

        # Feedback
        feedback = self.get_feedback_summary()
        if feedback:
            sections.append("Feedback: " + feedback)

        # Topics
        topics = self.get_topic_summary()
        if topics:
            sections.append(topics)

        if not sections:
            return ""

        return "[MEMORY CONTEXT]\n" + "\n".join(sections) + "\n[/MEMORY CONTEXT]"
