import asyncio
from datetime import datetime, timezone
from typing import Optional, List
from functools import partial

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config import get_settings
from models.schemas import MeetingResponse, CalendarEvent

settings = get_settings()


class GoogleCalendarService:
    """Service for Google Calendar and Meet integration."""
    
    SCOPES = [
        "https://www.googleapis.com/auth/calendar",
        "https://www.googleapis.com/auth/calendar.events"
    ]
    
    def __init__(self, access_token: str, refresh_token: Optional[str] = None):
        """Initialize with OAuth tokens."""
        self.credentials = Credentials(
            token=access_token,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret
        )
        self._service = None
    
    @property
    def service(self):
        """Lazily build the Calendar service."""
        if self._service is None:
            self._service = build("calendar", "v3", credentials=self.credentials)
        return self._service
    
    async def get_user_timezone(self) -> str:
        """
        Get the user's timezone from their Google Calendar settings.
        
        Returns:
            Timezone string (e.g., 'America/New_York', 'Asia/Kolkata')
            
        Raises:
            Exception: If unable to fetch timezone from Google Calendar
        """
        loop = asyncio.get_event_loop()
        calendar = await loop.run_in_executor(
            None,
            partial(
                self.service.calendars().get(calendarId="primary").execute
            )
        )
        return calendar.get("timeZone", "UTC")
    
    async def create_meeting(
        self,
        title: str,
        start_time: datetime,
        end_time: datetime,
        description: str = "",
        attendees: List[str] = None,
        timezone: str = "UTC"
    ) -> MeetingResponse:
        """
        Create a calendar event with Google Meet link.
        
        Args:
            title: Meeting title
            start_time: Meeting start time
            end_time: Meeting end time
            description: Meeting description
            attendees: List of attendee email addresses
            timezone: Timezone for the meeting
            
        Returns:
            MeetingResponse with meeting details and Meet link
        """
        event = {
            "summary": title,
            "description": description,
            "start": {
                "dateTime": start_time.isoformat(),
                "timeZone": timezone
            },
            "end": {
                "dateTime": end_time.isoformat(),
                "timeZone": timezone
            },
            "conferenceData": {
                "createRequest": {
                    "requestId": f"meeting-{datetime.now().timestamp()}",
                    "conferenceSolutionKey": {
                        "type": "hangoutsMeet"
                    }
                }
            }
        }
        
        if attendees:
            event["attendees"] = [{"email": email} for email in attendees]
        
        # Run sync API call in executor
        loop = asyncio.get_event_loop()
        created_event = await loop.run_in_executor(
            None,
            partial(
                self.service.events().insert(
                    calendarId="primary",
                    body=event,
                    conferenceDataVersion=1,
                    sendNotifications=True if attendees else False
                ).execute
            )
        )
        
        # Extract Meet link
        meet_link = ""
        if "conferenceData" in created_event:
            entry_points = created_event["conferenceData"].get("entryPoints", [])
            for entry in entry_points:
                if entry.get("entryPointType") == "video":
                    meet_link = entry.get("uri", "")
                    break
        
        return MeetingResponse(
            id=created_event["id"],
            title=created_event["summary"],
            description=created_event.get("description", ""),
            start_time=datetime.fromisoformat(
                created_event["start"]["dateTime"].replace("Z", "+00:00")
            ),
            end_time=datetime.fromisoformat(
                created_event["end"]["dateTime"].replace("Z", "+00:00")
            ),
            meet_link=meet_link,
            attendees=[a["email"] for a in created_event.get("attendees", [])]
        )
    
    async def get_upcoming_events(
        self,
        max_results: int = 10,
        time_min: Optional[datetime] = None
    ) -> List[CalendarEvent]:
        """
        Get upcoming calendar events.
        
        Args:
            max_results: Maximum number of events to return
            time_min: Start time for filtering (defaults to now)
            
        Returns:
            List of CalendarEvent objects
        """
        if time_min is None:
            time_min = datetime.now(timezone.utc)
        
        loop = asyncio.get_event_loop()
        events_result = await loop.run_in_executor(
            None,
            partial(
                self.service.events().list(
                    calendarId="primary",
                    timeMin=time_min.isoformat() + "Z",
                    maxResults=max_results,
                    singleEvents=True,
                    orderBy="startTime"
                ).execute
            )
        )
        
        events = events_result.get("items", [])
        calendar_events = []
        
        for event in events:
            # Handle all-day events vs timed events
            start = event["start"].get("dateTime", event["start"].get("date"))
            end = event["end"].get("dateTime", event["end"].get("date"))
            
            # Parse datetime
            try:
                start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
                end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
            except ValueError:
                # All-day event (date only)
                start_dt = datetime.strptime(start, "%Y-%m-%d")
                end_dt = datetime.strptime(end, "%Y-%m-%d")
            
            # Extract meet link if present
            meet_link = None
            if "conferenceData" in event:
                for entry in event["conferenceData"].get("entryPoints", []):
                    if entry.get("entryPointType") == "video":
                        meet_link = entry.get("uri")
                        break
            
            calendar_events.append(CalendarEvent(
                id=event["id"],
                title=event.get("summary", "No Title"),
                start_time=start_dt,
                end_time=end_dt,
                organizer=event.get("organizer", {}).get("email"),
                attendees=[a["email"] for a in event.get("attendees", [])],
                is_online_meeting=meet_link is not None,
                meeting_link=meet_link
            ))
        
        return calendar_events
    
    async def delete_event(self, event_id: str) -> bool:
        """Delete a calendar event."""
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                partial(
                    self.service.events().delete(
                        calendarId="primary",
                        eventId=event_id
                    ).execute
                )
            )
            return True
        except HttpError:
            return False
    
    async def update_event(
        self,
        event_id: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> Optional[CalendarEvent]:
        """Update an existing calendar event."""
        try:
            loop = asyncio.get_event_loop()
            
            # Get existing event
            event = await loop.run_in_executor(
                None,
                partial(
                    self.service.events().get(
                        calendarId="primary",
                        eventId=event_id
                    ).execute
                )
            )
            
            # Update fields
            if title:
                event["summary"] = title
            if description:
                event["description"] = description
            if start_time:
                event["start"]["dateTime"] = start_time.isoformat()
            if end_time:
                event["end"]["dateTime"] = end_time.isoformat()
            
            # Save updates
            updated_event = await loop.run_in_executor(
                None,
                partial(
                    self.service.events().update(
                        calendarId="primary",
                        eventId=event_id,
                        body=event
                    ).execute
                )
            )
            
            return CalendarEvent(
                id=updated_event["id"],
                title=updated_event.get("summary", "No Title"),
                start_time=datetime.fromisoformat(
                    updated_event["start"]["dateTime"].replace("Z", "+00:00")
                ),
                end_time=datetime.fromisoformat(
                    updated_event["end"]["dateTime"].replace("Z", "+00:00")
                ),
                organizer=updated_event.get("organizer", {}).get("email"),
                attendees=[a["email"] for a in updated_event.get("attendees", [])],
                is_online_meeting="conferenceData" in updated_event,
                meeting_link=None
            )
        except HttpError:
            return None
