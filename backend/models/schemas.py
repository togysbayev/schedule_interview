from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, timezone
from enum import Enum


def utc_now():
    return datetime.now(timezone.utc)


class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ChatMessage(BaseModel):
    role: MessageRole
    content: str
    timestamp: datetime = Field(default_factory=utc_now)


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    message: str
    session_id: str
    meeting_created: bool = False
    meeting_link: Optional[str] = None


class MeetingRequest(BaseModel):
    title: str
    description: Optional[str] = None
    start_time: datetime
    end_time: datetime
    attendees: List[str] = []
    generate_description: bool = True


class MeetingResponse(BaseModel):
    id: str
    title: str
    description: str
    start_time: datetime
    end_time: datetime
    meet_link: str
    attendees: List[str] = []


class GeneratedMeetingContent(BaseModel):
    title: str
    description: str
    agenda: List[str]
    expected_outcomes: List[str]


class OAuthToken(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "Bearer"
    expires_at: datetime
    scope: Optional[str] = None


class UserSession(BaseModel):
    user_id: str
    google_connected: bool = False
    created_at: datetime = Field(default_factory=utc_now)


class CalendarEvent(BaseModel):
    id: str
    title: str
    start_time: datetime
    end_time: datetime
    organizer: Optional[str] = None
    attendees: List[str] = []
    is_online_meeting: bool = False
    meeting_link: Optional[str] = None
