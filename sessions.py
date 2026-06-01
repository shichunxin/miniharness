import json
import os
import time
import uuid

import redis
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Any, Optional, List


class MessageRole(Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"

@dataclass
class Message:
    """消息"""
    role:MessageRole
    content:str
    timestamp:float = field(default_factory=lambda:time.time())
    metadata:Dict[str,Any] = field(default_factory=dict)
    message_id: Optional[str] = None

@dataclass
class ConversationTurn:
    """会话轮次"""
    turn_id:str
    user_message:Message
    assistant_message:Message
    tool_messages:Message
    metadata:Dict[str, Any] = field(default_factory=dict)

@dataclass
class Session:
    session_id:str
    tenant_id:str
    agent_id:str
    turns:List[ConversationTurn]=field(default_factory=List)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=lambda: time.time())
    updated_at: float = field(default_factory=lambda: time.time())
    version: int = 0

    def add_turn(self,conv:ConversationTurn):
        self.turns.append(conv)
        self.updated_at = time.time()

    def get_all_messages(self)->List[Message]:
        list = []
        for turn in self.turns:
            list.append(turn.user_message)
            if turn.assistant_message:
                list.append(turn.assistant_message)
            list.extend(turn.tool_messages)
        return list

    def get_recent_messages(self, limit: int) -> List[Message]:
        all_message = self.get_all_messages()
        return all_message[-limit:]

class ContextAssembler:
    """上下文组装"""
    def __init__(self,max_token:int=4000,token_estimator=None):
        self.max_token = 4000
        self.token_estimator = token_estimator or self._simple_token_estimate

    def _simple_token_estimate(self, text: str) -> int:
        return len(text.split())

    def assemble_context(self,system_prompt:str,messages:List[Message],recent_first: bool = True)->List[Dict]:
        context = []
        if system_prompt:
            context.append({
                "role":"system",
                "content":system_prompt
            })
        if recent_first:
            reversed(messages)
        total_tokens = self._simple_token_estimate(system_prompt)
        for msg in messages:
            msg_tokens = self._simple_token_estimate(msg.content)
            if total_tokens > msg_tokens > self.max_token:
                break
            context.append({
                "role":msg.role.value,
                "content":msg.content
            })
            total_tokens += msg_tokens
        if recent_first:
            context = context[0]+list(reversed(context[1:]))
        return context

class MemoryCompressor:
    """内存压缩"""
    def __init__(self):
        pass

    def summarize_old_messages(self,messages: List[Message],keep_recent: int = 10)->tuple[List[Message],Message]:
        if len(messages) < keep_recent:
            return messages,None
        recent_messages = messages[-keep_recent:]
        old_messages = messages[:-keep_recent]
        summary_content = self._create_summary(old_messages)
        summary_msg = Message(role=MessageRole.SYSTEM,content=summary_content,metadata={"type":"memory_summary"})
        return recent_messages,summary_msg

    def _create_summary(self, messages: List[Message]) -> str:
        user_messages = [m for m in messages if m.role == MessageRole.USER]
        assistant_messages = [m for m in messages if m.role == MessageRole.ASSISTANT]

        summary = f"Conversation summary: {len(messages)} messages, "
        summary += f"{len(user_messages)} user inputs, {len(assistant_messages)} assistant responses. "
        summary += f"Topics discussed: [topic summary would go here]"

        return summary


class SessionSerializer:
    """序列化"""
    @staticmethod
    def to_dict(session:Session)->dict[str,Any]:
        return {
            "session_id": session.session_id,
            "tenant_id": session.tenant_id,
            "agent_id": session.agent_id,
            "created_at": session.created_at,
            "updated_at": session.updated_at,
            "metadata": session.metadata,
            "turns": [SessionSerializer._turn_to_dict(turn) for turn in session.turns]
        }

    @staticmethod
    def _turn_to_dict(turn:ConversationTurn)->dict[str,Any]:
        return {
            "turn_id": turn.turn_id,
            "user_message": SessionSerializer._message_to_dict(turn.user_message),
            "assistant_message": SessionSerializer._message_to_dict(turn.assistant_message),
            "tool_messages": [SessionSerializer._message_to_dict(m) for m in turn.tool_messages],
            "metadata": turn.metadata
        }

    @staticmethod
    def _message_to_dict(message: Message)->dict[str,Any]:
        return {
            "role": message.role.value,
            "content": message.content,
            "timestamp": message.timestamp,
            "metadata": message.metadata,
            "message_id": message.message_id
        }

    @staticmethod
    def from_dict(data: Dict)->Session:
        turns = [SessionSerializer._turn_from_dict(t) for t in data["turns"]]
        return Session(
            session_id=data["session_id"],
            tenant_id=data["tenant_id"],
            agent_id=data["agent_id"],
            turns=turns,
            metadata=data.get("metadata", {}),
            created_at=data["created_at"],
            updated_at=data["updated_at"]
        )

    @staticmethod
    def _turn_from_dict(data: Dict) -> ConversationTurn:
        return ConversationTurn(
            turn_id=data["turn_id"],
            user_message=SessionSerializer._message_from_dict(data["user_message"]),
            assistant_message=SessionSerializer._message_from_dict(data["assistant_message"]) if data.get(
                "assistant_message") else None,
            tool_messages=[SessionSerializer._message_from_dict(m) for m in data.get("tool_messages", [])],
            metadata=data.get("metadata", {})
        )

    @staticmethod
    def _message_from_dict(data: Dict) -> Message:
        return Message(
            role=MessageRole(data["role"]),
            content=data["content"],
            timestamp=data["timestamp"],
            metadata=data.get("metadata", {}),
            message_id=data.get("message_id")
        )

class SessionLocalStorage:
    """session存储"""
    def __init__(self,storage_path:str="sessions"):
        self.storage_path = storage_path
        os.makedirs(storage_path,exist_ok=True)

    def _get_session_file(self,session_id:str)->str:
        return os.path.join(self.storage_path,f"{session_id}.json")

    def save(self,session:Session):
        data = SessionSerializer.to_dict(session)
        file_path = self._get_session_file(session.session_id)
        with open(file_path,"w",encoding='utf-8') as f:
            json.dump(data,f,ensure_ascii=False, indent=2)

    def load(self,session_id:str)->Optional[Session]:
        session_path = self._get_session_file(session_id)
        if not os.path.exists(session_path):
            return None
        with open(session_path,"r",encoding='utf-8') as f:
            session_json = json.loads(f)
            return SessionSerializer.from_dict(session_json)

    def list_session(self, tenant_id: Optional[str] = None,
                     agent_id: Optional[str] = None)-> List[str]:
        session_ids = []
        for filename in os.listdir(self.storage_path):
            if filename.endswith('.json'):
                session_id = filename[:-5]
                session = self.load(session_id)
                if session:
                    if tenant_id and session.tenant_id != tenant_id:
                        continue
                    if agent_id and session.agent_id != agent_id:
                        continue
                    session_ids.append(session_id)
        return session_ids


class SessionConfig:
    REDIS_HOST = "localhost"
    REDIS_PORT = 6379
    REDIS_DB = 0
    SESSION_TTL = 86400 * 7  # 7天
    LOCK_TIMEOUT = 30
    AFFINITY_TTL = 3600
    CACHE_TTL = 300
    MAX_CACHE_SIZE = 1000
    CONTEXT_MAX_TOKENS = 8000


class RedisKeyManager:
    SESSION_NAMESPACE = "agent:session"
    LOCK_NAMESPACE = "agent:session:lock"
    AFFINITY_NAMESPACE = "agent:session:affinity"
    METADATA_NAMESPACE = "agent:session:meta"
    TENANT_INDEX_NAMESPACE = "agent:tenant:sessions"
    AGENT_INDEX_NAMESPACE = "agent:agent:sessions"

    @classmethod
    def session(cls, session_id: str) -> str:
        return f"{cls.SESSION_NAMESPACE}:{session_id}"

    @classmethod
    def lock(cls, session_id: str) -> str:
        return f"{cls.LOCK_NAMESPACE}:{session_id}"

    @classmethod
    def affinity(cls, session_id: str) -> str:
        return f"{cls.AFFINITY_NAMESPACE}:{session_id}"

    @classmethod
    def metadata(cls, session_id: str) -> str:
        return f"{cls.METADATA_NAMESPACE}:{session_id}"

    @classmethod
    def tenant_index(cls, tenant_id: str) -> str:
        return f"{cls.TENANT_INDEX_NAMESPACE}:{tenant_id}"

    @classmethod
    def agent_index(cls, agent_id: str) -> str:
        return f"{cls.AGENT_INDEX_NAMESPACE}:{agent_id}"

class DistributedSessionStore:
    """分布式会话存储"""
    def __init__(self, redis_client: redis.Redis,
                 ttl_seconds: int = 86400):
        self.redis = redis_client
        self.ttl_seconds = ttl_seconds
        self.namespace = "agent_session"

    def _get_key(self, session_id: str) -> str:
        return f"{self.namespace}:{session_id}"

    def save(self, session: Session) -> bool:
        key = self._get_key(session.session_id)
        data = SessionSerializer.to_dict(session)
        try:
            self.redis.setex(key,self.ttl_seconds,json.dump(data))
            return True
        except Exception as e:
            print(f"Error saving session: {e}")
            return False

    def load(self,session_id:str)->Optional[Session]:
        key = self._get_key(session_id)
        try:
            data = self.redis.get(key)
            if data:
                self.redis.expire(key, self.ttl_seconds)
                return SessionSerializer.from_dict(json.loads(data))
        except Exception as e:
            print(f"Error loading session: {e}")
        return None

    def delete(self, session_id: str) -> bool:
        key = self._get_key(session_id)
        try:
            return bool(self.redis.delete(key))
        except Exception as e:
            print(f"Error delete session: {e}")
            return False

    def exists(self, session_id: str) -> bool:
        key = self._get_key(session_id)
        try:
            return bool(self.redis.exists(key))
        except Exception as e:
            print(f"Error exists session: {e}")
            return False

    def update_metadata(self, session_id: str, metadata_updates: Dict[str, Any]) -> bool:
        session = self.load(session_id)
        if not session:
            return False

        session.metadata.update(metadata_updates)
        session.updated_at = time.time()
        return self.save(session)


class SessionAffinityManager:
    """情和性管理"""
    def __init__(self, redis_client: redis.Redis,
                 affinity_ttl: int = 3600):
        self.redis = redis_client
        self.affinity_ttl = affinity_ttl
        self.namespace = "agent_affinity"

    def _get_affinity_key(self, session_id: str) -> str:
        return f"{self.namespace}:{session_id}"

    def set_affinity(self, session_id: str, instance_id: str):
        key = self._get_affinity_key(session_id)
        self.redis.setex(key, self.affinity_ttl, instance_id)

    def get_affinity(self, session_id: str) -> Optional[str]:
        key = self._get_affinity_key(session_id)
        return self.redis.get(key)

    def clear_affinity(self, session_id: str):
        key = self._get_affinity_key(session_id)
        self.redis.delete(key)


class LoadBalancer:
    def __init__(self, instances: list):
        self.instances = instances
        self.round_robin_index = 0

    def select_instance(self, session_id: Optional[str] = None,
                        affinity_manager: Optional[SessionAffinityManager] = None) -> str:
        if session_id and affinity_manager:
            preferred = affinity_manager.get_affinity(session_id)
            if preferred and preferred in self.instances:
                return preferred

        instance = self.instances[self.round_robin_index % len(self.instances)]
        self.round_robin_index += 1

        if session_id and affinity_manager:
            affinity_manager.set_affinity(session_id, instance)

        return instance


class SessionLockManager:
    def __init__(self, redis_client: redis.Redis,
                 lock_timeout: int = 30):
        self.redis = redis_client
        self.lock_timeout = lock_timeout
        self.namespace = "agent_session_lock"

    def _get_lock_key(self, session_id: str) -> str:
        return f"{self.namespace}:{session_id}"

    def acquire_lock(self, session_id: str, owner_id: str) -> bool:
        key = self._get_lock_key(session_id)
        token = f"{owner_id}:{uuid.uuid4()}"

        if self.redis.set(key, token, ex=self.lock_timeout, nx=True):
            return True
        return False

    def release_lock(self, session_id: str, owner_id: str) -> bool:
        key = self._get_lock_key(session_id)
        current = self.redis.get(key)

        if current and current.decode().startswith(f"{owner_id}:"):
            self.redis.delete(key)
            return True
        return False

    def is_locked(self, session_id: str) -> bool:
        key = self._get_lock_key(session_id)
        return bool(self.redis.exists(key))


class SafeSessionManager:
    def __init__(self, session_store: DistributedSessionStore,
                 lock_manager: SessionLockManager,
                 instance_id: str):
        self.store = session_store
        self.lock_manager = lock_manager
        self.instance_id = instance_id

    def update_session_safe(self, session_id: str,
                            update_fn) -> Optional[Session]:
        if not self.lock_manager.acquire_lock(session_id, self.instance_id):
            return None

        try:
            session = self.store.load(session_id)
            if not session:
                return None

            updated = update_fn(session)
            if updated:
                self.store.save(updated)

            return updated
        finally:
            self.lock_manager.release_lock(session_id, self.instance_id)

class SessionRepository:
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client

    def create(self, tenant_id: str, agent_id: str,
               metadata: Optional[Dict] = None) -> Session:
        session_id = str(uuid.uuid4())
        session = Session(
            session_id=session_id,
            tenant_id=tenant_id,
            agent_id=agent_id,
            metadata=metadata or {}
        )
        self.save(session)
        return session

    def save(self, session: Session):
        session.version += 1
        session.updated_at = time.time()

        data = self._serialize(session)
        pipe = self.redis.pipeline()

        pipe.setex(RedisKeyManager.session(session.session_id),
                   SessionConfig.SESSION_TTL,
                   json.dumps(data))

        pipe.hset(RedisKeyManager.metadata(session.session_id),
                  mapping={
                      "tenant_id": session.tenant_id,
                      "agent_id": session.agent_id,
                      "created_at": str(session.created_at),
                      "updated_at": str(session.updated_at),
                      "version": str(session.version),
                      "turn_count": str(len(session.turns))
                  })

        pipe.sadd(RedisKeyManager.tenant_index(session.tenant_id), session.session_id)
        pipe.sadd(RedisKeyManager.agent_index(session.agent_id), session.session_id)

        pipe.execute()

    def get(self, session_id: str) -> Optional[Session]:
        data = self.redis.get(RedisKeyManager.session(session_id))
        if not data:
            return None

        self.redis.expire(RedisKeyManager.session(session_id), SessionConfig.SESSION_TTL)
        return self._deserialize(json.loads(data))

    def list_by_tenant(self, tenant_id: str, limit: int = 100,
                       offset: int = 0) -> List[Dict]:
        session_ids = self.redis.smembers(RedisKeyManager.tenant_index(tenant_id))
        session_ids = list(session_ids)[offset:offset + limit]

        pipe = self.redis.pipeline()
        for sid in session_ids:
            pipe.hgetall(RedisKeyManager.metadata(sid))

        results = pipe.execute()
        return [dict(r) for r in results if r]

    def _serialize(self, session: Session) -> Dict:
        return {
            "session_id": session.session_id,
            "tenant_id": session.tenant_id,
            "agent_id": session.agent_id,
            "version": session.version,
            "created_at": session.created_at,
            "updated_at": session.updated_at,
            "metadata": session.metadata,
            "turns": [self._serialize_turn(t) for t in session.turns]
        }

    def _deserialize(self, data: Dict) -> Session:
        return Session(
            session_id=data["session_id"],
            tenant_id=data["tenant_id"],
            agent_id=data["agent_id"],
            version=data.get("version", 0),
            created_at=data["created_at"],
            updated_at=data["updated_at"],
            metadata=data.get("metadata", {}),
            turns=[self._deserialize_turn(t) for t in data.get("turns", [])]
        )

    def _serialize_turn(self, turn: ConversationTurn) -> Dict:
        return {
            "turn_id": turn.turn_id,
            "user_message": self._serialize_message(turn.user_message),
            "assistant_message": self._serialize_message(turn.assistant_message) if turn.assistant_message else None,
            "tool_messages": [self._serialize_message(m) for m in turn.tool_messages],
            "metadata": turn.metadata
        }

    def _deserialize_turn(self, data: Dict) -> ConversationTurn:
        return ConversationTurn(
            turn_id=data["turn_id"],
            user_message=self._deserialize_message(data["user_message"]),
            assistant_message=self._deserialize_message(data["assistant_message"]) if data.get(
                "assistant_message") else None,
            tool_messages=[self._deserialize_message(m) for m in data.get("tool_messages", [])],
            metadata=data.get("metadata", {})
        )

    def _serialize_message(self, msg: Message) -> Dict:
        return {
            "role": msg.role.value,
            "content": msg.content,
            "timestamp": msg.timestamp,
            "metadata": msg.metadata,
            "message_id": msg.message_id
        }

    def _deserialize_message(self, data: Dict) -> Message:
        return Message(
            role=MessageRole(data["role"]),
            content=data["content"],
            timestamp=data["timestamp"],
            metadata=data.get("metadata", {}),
            message_id=data.get("message_id")
        )

class SessionService:
    def __init__(self, redis_client: redis.Redis, instance_id: str):
        self.redis = redis_client
        self.repository = SessionRepository(redis_client)
        self.instance_id = instance_id
        self.cache = {}

    def create_session(self, tenant_id: str, agent_id: str,
                       metadata: Optional[Dict] = None) -> Session:
        return self.repository.create(tenant_id, agent_id, metadata)

    def get_session(self, session_id: str) -> Optional[Session]:
        if session_id in self.cache:
            return self.cache[session_id]

        session = self.repository.get(session_id)
        if session:
            self.cache[session_id] = session
        return session

    def add_message(self, session_id: str, role: MessageRole,
                    content: str, metadata: Optional[Dict] = None) -> Optional[Session]:
        lock_key = RedisKeyManager.lock(session_id)
        token = f"{self.instance_id}:{uuid.uuid4()}"

        if not self.redis.set(lock_key, token, ex=SessionConfig.LOCK_TIMEOUT, nx=True):
            return None

        try:
            session = self.repository.get(session_id)
            if not session:
                return None

            if role == MessageRole.USER:
                turn_id = str(uuid.uuid4())
                turn = ConversationTurn(
                    turn_id=turn_id,
                    user_message=Message(
                        role=role,
                        content=content,
                        message_id=str(uuid.uuid4()),
                        metadata=metadata or {}
                    )
                )
                session.turns.append(turn)
            else:
                if session.turns:
                    last_turn = session.turns[-1]
                    if role == MessageRole.ASSISTANT:
                        last_turn.assistant_message = Message(
                            role=role,
                            content=content,
                            message_id=str(uuid.uuid4()),
                            metadata=metadata or {}
                        )
                    elif role == MessageRole.TOOL:
                        last_turn.tool_messages.append(Message(
                            role=role,
                            content=content,
                            message_id=str(uuid.uuid4()),
                            metadata=metadata or {}
                        ))

            self.repository.save(session)

            if session_id in self.cache:
                self.cache[session_id] = session

            return session
        finally:
            current = self.redis.get(lock_key)
            if current and current.decode() == token:
                self.redis.delete(lock_key)

    def get_context(self, session_id: str, system_prompt: str,
                    max_tokens: int = SessionConfig.CONTEXT_MAX_TOKENS) -> List[Dict]:
        session = self.get_session(session_id)
        if not session:
            return [{"role": "system", "content": system_prompt}] if system_prompt else []

        context = [{"role": "system", "content": system_prompt}] if system_prompt else []

        total_tokens = len(system_prompt.split()) if system_prompt else 0

        for turn in reversed(session.turns):
            user_tokens = len(turn.user_message.content.split())
            if total_tokens + user_tokens > max_tokens:
                break

            context.append({
                "role": turn.user_message.role.value,
                "content": turn.user_message.content
            })
            total_tokens += user_tokens

            if turn.assistant_message:
                assis_tokens = len(turn.assistant_message.content.split())
                if total_tokens + assis_tokens > max_tokens:
                    break

                context.append({
                    "role": turn.assistant_message.role.value,
                    "content": turn.assistant_message.content
                })
                total_tokens += assis_tokens

        if len(context) > 1:
            context = [context[0]] + list(reversed(context[1:]))

        return context



