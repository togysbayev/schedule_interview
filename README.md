# Meeting Scheduler

A chat-based meeting scheduler that integrates with Google Calendar and creates Google Meet meetings. Built with FastAPI, React, and OpenAI.

## Features

- **Chat-based scheduling**: Natural language interface to schedule meetings
- **AI-powered descriptions**: Automatically generates professional meeting descriptions and agendas from titles
- **Google Calendar integration**: Reads and writes calendar events
- **Google Meet creation**: Creates calendar events with Google Meet links
- **Real-time updates**: WebSocket-based chat for instant responses
- **Session persistence**: Chat history stored in Redis

## Architecture

```
┌─────────────┐     WebSocket      ┌─────────────┐
│   React     │◄──────────────────►│   FastAPI   │
│   Frontend  │                    │   Backend   │
└─────────────┘                    └──────┬──────┘
                                          │
              ┌───────────────────────────┼───────────────────────────┐
              │                           │                           │
        ┌─────▼─────┐              ┌─────▼─────┐              ┌─────▼─────┐
        │   Redis   │              │  OpenAI   │              │  Calendar │
        │  Sessions │              │  (GPT-4)  │              │   APIs    │
        │  + OAuth  │              │           │              │           │
        └───────────┘              └───────────┘              └───────────┘
```

## Prerequisites

- Python 3.10+
- Node.js 18+
- Redis server
- OpenAI API key
- Google Cloud Console OAuth credentials

## Quick Start with Docker

The fastest way to run the application:

```bash
# Copy environment file and configure your credentials
cp .env.example .env
# Edit .env with your API keys

# Build and start all services
docker compose up --build

# Or run in detached mode
docker compose up -d --build
```

Access the application at http://localhost:3000

To stop:
```bash
docker compose down
```

---

## Manual Setup

### 1. Clone and Setup Backend

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Copy environment file from root
cp ../.env.example .env
```

### 2. Configure Environment Variables

Edit `backend/.env` and fill in your credentials:

```env
# OpenAI
OPENAI_API_KEY=sk-...

# Google (from Google Cloud Console > APIs & Services > Credentials)
GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-client-secret
```

### 3. Setup Google Cloud OAuth

1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Create a new project or select existing
3. Enable "Google Calendar API"
4. Go to "APIs & Services" > "Credentials"
5. Create OAuth 2.0 Client ID (Web application)
6. Add authorized redirect URI: `http://localhost:8000/auth/google/callback`
7. Configure OAuth consent screen

### 4. Start Redis

```bash
# Using Docker
docker run -d -p 6379:6379 redis

# Or using Homebrew (macOS)
brew services start redis

# Or using apt (Ubuntu/Debian)
sudo apt install redis-server
sudo systemctl start redis
```

### 5. Start Backend

```bash
cd backend
source venv/bin/activate
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 6. Setup and Start Frontend

```bash
cd frontend

# Install dependencies
npm install

# Start development server
npm run dev
```

### 7. Access the Application

Open http://localhost:5173 in your browser.

## Usage

1. **Connect Account**: Click "Connect" for Google in the sidebar
2. **Start Chatting**: Type natural language like:
   - "Schedule a meeting tomorrow at 2pm called Team Standup"
   - "Create a 1-hour review session next Monday at 10am"
   - "Set up a project kickoff meeting for Friday afternoon"
3. **Get Meeting Link**: The AI will create the meeting and provide a Google Meet link

## API Endpoints

### Authentication
- `GET /auth/google/login` - Initiate Google OAuth
- `GET /auth/status` - Check authentication status

### Chat
- `WebSocket /chat/ws/{session_id}` - Real-time chat
- `POST /chat/message` - REST endpoint for chat
- `GET /chat/history/{session_id}` - Get chat history

### Calendar
- `POST /calendar/meetings` - Create a meeting
- `GET /calendar/meetings` - List upcoming meetings
- `POST /calendar/meetings/generate-content` - Generate meeting description from title

## Project Structure

```
schedule_interview/
├── backend/
│   ├── main.py                 # FastAPI app entry point
│   ├── config.py               # Configuration/settings
│   ├── requirements.txt        # Python dependencies
│   ├── routers/
│   │   ├── auth.py             # OAuth endpoints
│   │   ├── chat.py             # WebSocket & chat
│   │   └── calendar.py         # Calendar operations
│   ├── services/
│   │   ├── redis_service.py    # Redis token/session management
│   │   ├── agent.py            # LangChain/OpenAI agent
│   │   └── google_calendar.py  # Google Calendar/Meet
│   └── models/
│       └── schemas.py          # Pydantic models
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── main.jsx
│   │   ├── index.css
│   │   └── components/
│   │       ├── Chat.jsx
│   │       ├── Header.jsx
│   │       └── AuthStatus.jsx
│   ├── package.json
│   └── vite.config.js
└── README.md
```

## License

MIT
