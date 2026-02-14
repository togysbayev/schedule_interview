from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query

from config import get_settings
from models.schemas import MeetingRequest, MeetingResponse, CalendarEvent, GeneratedMeetingContent
from services.redis_service import get_token_store
from services.google_calendar import GoogleCalendarService
from services.agent import get_meeting_agent

settings = get_settings()
router = APIRouter()


@router.post("/meetings", response_model=MeetingResponse)
async def create_meeting(
    request: MeetingRequest,
    user_id: str = Query(...)
):
    """
    Create a new meeting with Google Meet link.
    
    If generate_description is True, uses AI to generate
    professional description and agenda from title.
    """
    token_store = get_token_store()
    google_tokens = await token_store.get_google_token(user_id)
    
    if not google_tokens:
        raise HTTPException(
            status_code=401,
            detail="Google account not connected. Please authenticate first."
        )
    
    description = request.description or ""
    
    # Generate description if requested
    if request.generate_description and not request.description:
        agent = get_meeting_agent()
        generated = await agent.generate_meeting_content(request.title)
        
        agenda_text = "\n".join(f"• {item}" for item in generated.get("agenda", []))
        description = f"""{generated.get('description', '')}

Agenda:
{agenda_text}

Expected Outcomes:
{chr(10).join(f'• {item}' for item in generated.get('expected_outcomes', []))}"""
    
    # Create meeting with Google Calendar
    calendar_service = GoogleCalendarService(
        access_token=google_tokens["access_token"],
        refresh_token=google_tokens.get("refresh_token")
    )
    
    meeting = await calendar_service.create_meeting(
        title=request.title,
        start_time=request.start_time,
        end_time=request.end_time,
        description=description,
        attendees=request.attendees
    )
    
    return meeting


@router.get("/meetings", response_model=List[CalendarEvent])
async def get_upcoming_meetings(
    user_id: str = Query(...),
    max_results: int = Query(10, ge=1, le=50)
):
    """Get upcoming meetings from Google Calendar."""
    token_store = get_token_store()
    
    tokens = await token_store.get_google_token(user_id)
    if not tokens:
        raise HTTPException(status_code=401, detail="Google account not connected")
    
    service = GoogleCalendarService(
        access_token=tokens["access_token"],
        refresh_token=tokens.get("refresh_token")
    )
    return await service.get_upcoming_events(max_results=max_results)


@router.delete("/meetings/{event_id}")
async def delete_meeting(
    event_id: str,
    user_id: str = Query(...)
):
    """Delete a meeting from Google Calendar."""
    token_store = get_token_store()
    
    tokens = await token_store.get_google_token(user_id)
    if not tokens:
        raise HTTPException(status_code=401, detail="Google account not connected")
    
    service = GoogleCalendarService(
        access_token=tokens["access_token"],
        refresh_token=tokens.get("refresh_token")
    )
    success = await service.delete_event(event_id)
    
    if not success:
        raise HTTPException(status_code=404, detail="Meeting not found or could not be deleted")
    
    return {"status": "success", "message": "Meeting deleted"}


@router.post("/meetings/generate-content", response_model=GeneratedMeetingContent)
async def generate_meeting_content(
    title: str = Query(..., description="Meeting title to generate content for"),
    context: Optional[str] = Query(None, description="Additional context for generation")
):
    """
    Generate professional meeting description, agenda, and outcomes from a title.
    Uses AI to create appropriate content based on the meeting title.
    """
    agent = get_meeting_agent()
    generated = await agent.generate_meeting_content(title, context)
    
    return GeneratedMeetingContent(
        title=title,
        description=generated.get("description", ""),
        agenda=generated.get("agenda", []),
        expected_outcomes=generated.get("expected_outcomes", [])
    )
