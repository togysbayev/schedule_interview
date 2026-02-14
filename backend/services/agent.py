import json
import dateparser
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from zoneinfo import ZoneInfo
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from config import get_settings

settings = get_settings()

# Get local timezone from settings
def get_local_timezone() -> str:
    """Get timezone from settings."""
    return settings.timezone


SYSTEM_PROMPT = """You are a professional meeting scheduler assistant. Your job is to help users schedule meetings by:

1. Understanding their meeting request from natural language
2. Generating professional meeting descriptions and agendas
3. Extracting meeting details (title, time, duration, attendees)

When a user asks to schedule a meeting, extract the following information:
- title: The meeting title/subject
- date_time: When the meeting should occur (parse natural language like "tomorrow at 2pm", "next Monday")
- duration: Meeting duration in minutes (default to 30 if not specified)
- attendees: List of email addresses if mentioned
- description: A professional meeting description (generate if not provided)
- agenda: Suggested agenda items (generate based on title)

Always respond in JSON format when scheduling a meeting:
{{
    "action": "schedule_meeting",
    "title": "Meeting Title",
    "date_time": "ISO format datetime",
    "duration_minutes": 30,
    "attendees": ["email@example.com"],
    "description": "Professional meeting description",
    "agenda": ["Agenda item 1", "Agenda item 2"]
}}

For general conversation, respond naturally without JSON.

If you need more information to schedule a meeting, ask clarifying questions.
Current date/time for reference: {current_time}
User timezone: {timezone}

IMPORTANT: When generating date_time in your JSON response, include the timezone offset. For example: "2026-02-11T15:00:00-06:00" for 3 PM CST.
"""


class MeetingAgent:
    """LangChain-powered agent for meeting scheduling and description generation."""
    
    def __init__(self):
        self.llm = ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            temperature=0.7
        )
    
    async def process_message(
        self, 
        user_message: str,
        conversation_history: List[Dict[str, str]] = None,
        user_timezone: str = None
    ) -> Dict[str, Any]:
        """
        Process user message and return response.
        
        Args:
            user_message: The user's message
            conversation_history: Previous messages for context
            user_timezone: User's timezone from Google Calendar (e.g., 'Asia/Kolkata')
        
        Returns dict with:
        - response: The text response to show user
        - action: Optional action type (schedule_meeting, etc.)
        - meeting_data: Optional extracted meeting data
        """
        # Use user's timezone from Google Calendar if available, otherwise fall back to config
        local_tz = user_timezone or get_local_timezone()
        try:
            tz_info = ZoneInfo(local_tz)
            current_time = datetime.now(tz_info)
        except Exception:
            current_time = datetime.now()
            local_tz = "UTC"
            
        messages = [
            SystemMessage(content=SYSTEM_PROMPT.format(
                current_time=current_time.strftime("%Y-%m-%d %H:%M:%S %Z"),
                timezone=local_tz
            ))
        ]
        
        # Add conversation history for context
        if conversation_history:
            for msg in conversation_history[-10:]:  # Last 10 messages for context
                if msg["role"] == "user":
                    messages.append(HumanMessage(content=msg["content"]))
                elif msg["role"] == "assistant":
                    messages.append(AIMessage(content=msg["content"]))
        
        messages.append(HumanMessage(content=user_message))
        
        # Get response from LLM
        response = await self.llm.ainvoke(messages)
        response_text = response.content
        
        # Try to parse as JSON for meeting scheduling
        result = {
            "response": response_text,
            "action": None,
            "meeting_data": None
        }
        
        try:
            # Check if response contains JSON
            if "{" in response_text and "}" in response_text:
                # Extract JSON from response
                json_start = response_text.find("{")
                json_end = response_text.rfind("}") + 1
                json_str = response_text[json_start:json_end]
                parsed = json.loads(json_str)
                
                if parsed.get("action") == "schedule_meeting":
                    result["action"] = "schedule_meeting"
                    result["meeting_data"] = self._process_meeting_data(parsed, local_tz)
                    # Clean response for user
                    result["response"] = self._format_meeting_confirmation(result["meeting_data"])
        except json.JSONDecodeError:
            pass
        
        return result
    
    def _process_meeting_data(self, data: Dict[str, Any], user_timezone: str = None) -> Dict[str, Any]:
        """Process and validate meeting data from LLM response."""
        # Parse the datetime with timezone awareness
        date_time_str = data.get("date_time", "")
        local_tz = user_timezone or get_local_timezone()
        
        # Try ISO format first
        try:
            start_time = datetime.fromisoformat(date_time_str.replace("Z", "+00:00"))
        except ValueError:
            # Fall back to dateparser for natural language with timezone settings
            start_time = dateparser.parse(
                date_time_str,
                settings={
                    'TIMEZONE': local_tz,
                    'RETURN_AS_TIMEZONE_AWARE': True,
                    'PREFER_DATES_FROM': 'future'
                }
            )
            if not start_time:
                try:
                    tz_info = ZoneInfo(local_tz)
                    start_time = datetime.now(tz_info) + timedelta(hours=1)
                except Exception:
                    start_time = datetime.now() + timedelta(hours=1)
        
        duration = data.get("duration_minutes", 30)
        end_time = start_time + timedelta(minutes=duration)
        
        return {
            "title": data.get("title", "Meeting"),
            "description": data.get("description", ""),
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "duration_minutes": duration,
            "attendees": data.get("attendees", []),
            "agenda": data.get("agenda", [])
        }
    
    def _format_meeting_confirmation(self, meeting_data: Dict[str, Any]) -> str:
        """Format meeting data for user confirmation."""
        start = datetime.fromisoformat(meeting_data["start_time"])
        
        agenda_text = ""
        if meeting_data.get("agenda"):
            agenda_items = "\n".join(f"  • {item}" for item in meeting_data["agenda"])
            agenda_text = f"\n\n📋 Agenda:\n{agenda_items}"
        
        return f"""I'll schedule the following meeting:

📅 **{meeting_data['title']}**
🕐 {start.strftime('%A, %B %d, %Y at %I:%M %p')}
⏱️ Duration: {meeting_data['duration_minutes']} minutes

{meeting_data['description']}{agenda_text}

Creating your Google Meet link now..."""
    
    async def generate_meeting_content(
        self, 
        title: str,
        context: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generate professional meeting description and agenda from title.
        
        Args:
            title: The meeting title
            context: Optional additional context
            
        Returns:
            Dict with description, agenda, and expected_outcomes
        """
        prompt = f"""Generate professional meeting content for a meeting titled: "{title}"

{f'Additional context: {context}' if context else ''}

Respond in JSON format:
{{
    "description": "A professional 2-3 sentence meeting description",
    "agenda": ["Agenda item 1", "Agenda item 2", "Agenda item 3"],
    "expected_outcomes": ["Outcome 1", "Outcome 2"]
}}"""

        messages = [
            SystemMessage(content="You are a professional meeting assistant. Generate concise, professional meeting content."),
            HumanMessage(content=prompt)
        ]
        
        response = await self.llm.ainvoke(messages)
        
        try:
            # Parse JSON from response
            json_start = response.content.find("{")
            json_end = response.content.rfind("}") + 1
            return json.loads(response.content[json_start:json_end])
        except (json.JSONDecodeError, ValueError):
            # Fallback content
            return {
                "description": f"Meeting to discuss {title}.",
                "agenda": [
                    "Introduction and objectives",
                    f"Discussion: {title}",
                    "Action items and next steps"
                ],
                "expected_outcomes": [
                    "Clear understanding of topics discussed",
                    "Defined action items with owners"
                ]
            }
    
    async def parse_scheduling_intent(
        self, 
        message: str
    ) -> Optional[Dict[str, Any]]:
        """
        Parse a message for scheduling intent without full conversation.
        Quick extraction of meeting details.
        """
        prompt = f"""Extract meeting scheduling details from this message: "{message}"

If this is a meeting scheduling request, respond with JSON:
{{
    "is_scheduling_request": true,
    "title": "extracted title or null",
    "date_time_text": "extracted time reference or null",
    "duration_text": "extracted duration or null",
    "attendees": ["extracted emails"] or []
}}

If this is NOT a scheduling request:
{{
    "is_scheduling_request": false
}}"""

        messages = [
            SystemMessage(content="Extract meeting scheduling intent from user messages. Be precise."),
            HumanMessage(content=prompt)
        ]
        
        response = await self.llm.ainvoke(messages)
        
        try:
            json_start = response.content.find("{")
            json_end = response.content.rfind("}") + 1
            return json.loads(response.content[json_start:json_end])
        except (json.JSONDecodeError, ValueError):
            return {"is_scheduling_request": False}


# Singleton instance
meeting_agent = MeetingAgent()


def get_meeting_agent() -> MeetingAgent:
    """Dependency for getting MeetingAgent instance."""
    return meeting_agent
