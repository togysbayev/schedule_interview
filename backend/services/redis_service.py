import redis.asyncio as redis
import json
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any
from config import get_settings

settings = get_settings()


class RedisManager:
    """Manages Redis connection lifecycle."""
    
    def __init__(self):
        self.redis: Optional[redis.Redis] = None
    
    async def connect(self):
        """Connect to Redis."""
        self.redis = redis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True
        )
    
    async def disconnect(self):
        """Disconnect from Redis."""
        if self.redis:
            await self.redis.close()
    
    async def ping(self) -> bool:
        """Check Redis connection."""
        try:
            if self.redis:
                await self.redis.ping()
                return True
        except Exception:
            pass
        return False
    
    def get_client(self) -> redis.Redis:
        """Get Redis client instance."""
        if not self.redis:
            raise RuntimeError("Redis not connected")
        return self.redis


# Global Redis manager instance
redis_manager = RedisManager()


class TokenStore:
    """Manages OAuth tokens in Redis."""
    
    GOOGLE_PREFIX = "oauth:google:"
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
    
    async def store_google_token(
        self, 
        user_id: str, 
        tokens: Dict[str, Any],
        expires_in: int = 3600
    ):
        """Store Google OAuth tokens."""
        key = f"{self.GOOGLE_PREFIX}{user_id}"
        await self.redis.setex(
            key,
            timedelta(seconds=expires_in - 300),
            json.dumps({
                "access_token": tokens["access_token"],
                "refresh_token": tokens.get("refresh_token"),
                "token_type": tokens.get("token_type", "Bearer"),
                "expires_at": tokens.get("expires_at",
                    (datetime.now(timezone.utc) + timedelta(seconds=expires_in)).isoformat()
                ),
                "scope": tokens.get("scope")
            })
        )
    
    async def get_google_token(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve Google OAuth tokens."""
        data = await self.redis.get(f"{self.GOOGLE_PREFIX}{user_id}")
        return json.loads(data) if data else None
    
    async def delete_google_token(self, user_id: str):
        """Delete Google OAuth tokens."""
        await self.redis.delete(f"{self.GOOGLE_PREFIX}{user_id}")
    
    async def has_google_token(self, user_id: str) -> bool:
        """Check if Google token exists."""
        return await self.redis.exists(f"{self.GOOGLE_PREFIX}{user_id}") > 0


class ChatSessionManager:
    """Manages chat conversation sessions in Redis."""
    
    SESSION_PREFIX = "chat:session:"
    SESSION_TTL = 3600 * 24  # 24 hours
    MAX_MESSAGES = 50
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
    
    async def add_message(
        self, 
        session_id: str, 
        role: str, 
        content: str
    ):
        """Add message to conversation history."""
        key = f"{self.SESSION_PREFIX}{session_id}"
        message = json.dumps({
            "role": role,
            "content": content,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })
        
        # Use Redis pipeline for atomic operations
        async with self.redis.pipeline() as pipe:
            pipe.rpush(key, message)
            pipe.expire(key, self.SESSION_TTL)
            pipe.ltrim(key, -self.MAX_MESSAGES, -1)
            await pipe.execute()
    
    async def get_conversation(self, session_id: str) -> List[Dict[str, Any]]:
        """Get full conversation history."""
        key = f"{self.SESSION_PREFIX}{session_id}"
        messages = await self.redis.lrange(key, 0, -1)
        return [json.loads(m) for m in messages]
    
    async def get_recent_messages(
        self, 
        session_id: str, 
        count: int = 10
    ) -> List[Dict[str, Any]]:
        """Get recent messages for context."""
        key = f"{self.SESSION_PREFIX}{session_id}"
        messages = await self.redis.lrange(key, -count, -1)
        return [json.loads(m) for m in messages]
    
    async def clear_session(self, session_id: str):
        """Clear conversation history."""
        await self.redis.delete(f"{self.SESSION_PREFIX}{session_id}")
    
    async def session_exists(self, session_id: str) -> bool:
        """Check if session exists."""
        return await self.redis.exists(f"{self.SESSION_PREFIX}{session_id}") > 0
    
    async def set_session_data(
        self, 
        session_id: str, 
        key: str, 
        value: Any
    ):
        """Store arbitrary session data."""
        data_key = f"{self.SESSION_PREFIX}{session_id}:data"
        await self.redis.hset(data_key, key, json.dumps(value))
        await self.redis.expire(data_key, self.SESSION_TTL)
    
    async def get_session_data(
        self, 
        session_id: str, 
        key: str
    ) -> Optional[Any]:
        """Retrieve session data."""
        data_key = f"{self.SESSION_PREFIX}{session_id}:data"
        value = await self.redis.hget(data_key, key)
        return json.loads(value) if value else None


def get_token_store() -> TokenStore:
    """Dependency for getting TokenStore instance."""
    return TokenStore(redis_manager.get_client())


def get_session_manager() -> ChatSessionManager:
    """Dependency for getting ChatSessionManager instance."""
    return ChatSessionManager(redis_manager.get_client())
