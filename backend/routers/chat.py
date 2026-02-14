import uuid
from datetime import datetime, timezone
from typing import Dict

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from pydantic import BaseModel

from config import get_settings
from services.redis_service import get_token_store, get_session_manager
from services.agent import get_meeting_agent
from services.google_calendar import GoogleCalendarService

settings = get_settings()
router = APIRouter()


class ConnectionManager:
    """Manages WebSocket connections."""
    
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
    
    async def connect(self, session_id: str, websocket: WebSocket):
        """Accept and store a WebSocket connection."""
        await websocket.accept()
        self.active_connections[session_id] = websocket
    
    def disconnect(self, session_id: str):
        """Remove a WebSocket connection."""
        if session_id in self.active_connections:
            del self.active_connections[session_id]
    
    async def send_message(self, session_id: str, message: dict):
        """Send a message to a specific session."""
        if session_id in self.active_connections:
            await self.active_connections[session_id].send_json(message)
    
    async def broadcast(self, message: dict):
        """Send a message to all connected clients."""
        for connection in self.active_connections.values():
            await connection.send_json(message)


manager = ConnectionManager()


@router.websocket("/ws/{session_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    session_id: str,
    user_id: str = Query(...)
):
    """
    WebSocket endpoint for chat communication.
    
    Messages from client:
    {
        "type": "message",
        "content": "user message text"
    }
    
    Messages to client:
    {
        "type": "message" | "meeting_created" | "error" | "status",
        "content": "response text",
        "meeting_link": "optional meet link",
        "timestamp": "ISO timestamp"
    }
    """
    await manager.connect(session_id, websocket)
    
    session_manager = get_session_manager()
    token_store = get_token_store()
    agent = get_meeting_agent()
    
    try:
        # Send welcome message
        await manager.send_message(session_id, {
            "type": "status",
            "content": "Connected to Meeting Scheduler. How can I help you schedule a meeting today?",
            "timestamp": datetime.now(timezone.utc).isoformat()
        })
        
        # Check auth status and notify
        google_connected = await token_store.has_google_token(user_id)
        
        if not google_connected:
            await manager.send_message(session_id, {
                "type": "auth_required",
                "provider": "google",
                "content": "Please connect your Google account to create Google Meet meetings.",
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
        
        while True:
            # Receive message from client
            data = await websocket.receive_json()
            
            if data.get("type") == "message":
                user_message = data.get("content", "").strip()
                
                if not user_message:
                    continue
                
                # Store user message in session
                await session_manager.add_message(session_id, "user", user_message)
                
                # Get conversation history for context
                history = await session_manager.get_recent_messages(session_id, count=10)
                
                # Get user's timezone and calendar service if connected
                user_timezone = None
                calendar_service = None
                google_tokens = await token_store.get_google_token(user_id)
                if google_tokens:
                    calendar_service = GoogleCalendarService(
                        access_token=google_tokens["access_token"],
                        refresh_token=google_tokens.get("refresh_token")
                    )
                    try:
                        user_timezone = await calendar_service.get_user_timezone()
                    except Exception:
                        pass  # Fall back to default timezone
                
                # Process with AI agent
                try:
                    result = await agent.process_message(user_message, history, user_timezone)
                    
                    # Check if we need to create a meeting
                    if result.get("action") == "schedule_meeting" and result.get("meeting_data"):
                        meeting_data = result["meeting_data"]
                        
                        # Check if Google is connected
                        if not calendar_service:
                            await manager.send_message(session_id, {
                                "type": "auth_required",
                                "provider": "google",
                                "content": "Please connect your Google account first to create meetings.",
                                "timestamp": datetime.now(timezone.utc).isoformat()
                            })
                            continue
                        
                        # Create Google Meet meeting
                        try:
                            meeting = await calendar_service.create_meeting(
                                title=meeting_data["title"],
                                start_time=datetime.fromisoformat(meeting_data["start_time"]),
                                end_time=datetime.fromisoformat(meeting_data["end_time"]),
                                description=meeting_data.get("description", ""),
                                attendees=meeting_data.get("attendees", [])
                            )
                            
                            # Send success response
                            response_content = f"""✅ Meeting created successfully!

📅 **{meeting.title}**
🕐 {meeting.start_time.strftime('%A, %B %d, %Y at %I:%M %p')}
🔗 **Google Meet Link:** {meeting.meet_link}

The meeting has been added to your Google Calendar."""

                            await manager.send_message(session_id, {
                                "type": "meeting_created",
                                "content": response_content,
                                "meeting_link": meeting.meet_link,
                                "meeting_id": meeting.id,
                                "timestamp": datetime.now(timezone.utc).isoformat()
                            })
                            
                            # Store assistant response
                            await session_manager.add_message(session_id, "assistant", response_content)
                            
                        except Exception as e:
                            await manager.send_message(session_id, {
                                "type": "error",
                                "content": f"Failed to create meeting: {str(e)}",
                                "timestamp": datetime.now(timezone.utc).isoformat()
                            })
                    else:
                        # Regular response (no meeting creation)
                        await manager.send_message(session_id, {
                            "type": "message",
                            "content": result["response"],
                            "timestamp": datetime.now(timezone.utc).isoformat()
                        })
                        
                        # Store assistant response
                        await session_manager.add_message(session_id, "assistant", result["response"])
                
                except Exception as e:
                    await manager.send_message(session_id, {
                        "type": "error",
                        "content": f"Error processing message: {str(e)}",
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    })
            
            elif data.get("type") == "ping":
                await manager.send_message(session_id, {
                    "type": "pong",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                })
    
    except WebSocketDisconnect:
        manager.disconnect(session_id)


# =============================================================================
# REST endpoints for chat (alternative to WebSocket)
# =============================================================================

class ChatMessageRequest(BaseModel):
    message: str
    session_id: str = None


class ChatMessageResponse(BaseModel):
    response: str
    session_id: str
    meeting_created: bool = False
    meeting_link: str = None
    meeting_id: str = None


@router.post("/message", response_model=ChatMessageResponse)
async def send_message(
    request: ChatMessageRequest,
    user_id: str = Query(...)
):
    """
    REST endpoint for sending chat messages.
    Alternative to WebSocket for simple integrations.
    """
    session_id = request.session_id or str(uuid.uuid4())
    
    session_manager = get_session_manager()
    token_store = get_token_store()
    agent = get_meeting_agent()
    
    # Store user message
    await session_manager.add_message(session_id, "user", request.message)
    
    # Get conversation history
    history = await session_manager.get_recent_messages(session_id, count=10)
    
    # Get user's timezone and calendar service if connected
    user_timezone = None
    calendar_service = None
    google_tokens = await token_store.get_google_token(user_id)
    if google_tokens:
        calendar_service = GoogleCalendarService(
            access_token=google_tokens["access_token"],
            refresh_token=google_tokens.get("refresh_token")
        )
        try:
            user_timezone = await calendar_service.get_user_timezone()
        except Exception:
            pass  # Fall back to default timezone
    
    # Process with agent
    result = await agent.process_message(request.message, history, user_timezone)
    
    response = ChatMessageResponse(
        response=result["response"],
        session_id=session_id
    )
    
    # Handle meeting creation
    if result.get("action") == "schedule_meeting" and result.get("meeting_data"):
        meeting_data = result["meeting_data"]
        
        if not calendar_service:
            response.response = "Please connect your Google account first to create meetings."
            return response
        
        try:
            meeting = await calendar_service.create_meeting(
                title=meeting_data["title"],
                start_time=datetime.fromisoformat(meeting_data["start_time"]),
                end_time=datetime.fromisoformat(meeting_data["end_time"]),
                description=meeting_data.get("description", ""),
                attendees=meeting_data.get("attendees", [])
            )
            
            response.meeting_created = True
            response.meeting_link = meeting.meet_link
            response.meeting_id = meeting.id
            response.response = f"Meeting created! Join link: {meeting.meet_link}"
            
        except Exception as e:
            response.response = f"Failed to create meeting: {str(e)}"
    
    # Store assistant response
    await session_manager.add_message(session_id, "assistant", response.response)
    
    return response


@router.get("/history/{session_id}")
async def get_chat_history(session_id: str):
    """Get chat history for a session."""
    session_manager = get_session_manager()
    history = await session_manager.get_conversation(session_id)
    return {"session_id": session_id, "messages": history}


@router.delete("/history/{session_id}")
async def clear_chat_history(session_id: str):
    """Clear chat history for a session."""
    session_manager = get_session_manager()
    await session_manager.clear_session(session_id)
    return {"status": "success", "message": "Chat history cleared"}
