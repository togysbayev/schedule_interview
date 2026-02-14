import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import RedirectResponse
import httpx

from config import get_settings
from services.redis_service import get_token_store

settings = get_settings()
router = APIRouter()


# OAuth state storage (in-memory for simplicity, could use Redis)
oauth_states = {}


def generate_state() -> str:
    """Generate secure random state for OAuth."""
    return secrets.token_urlsafe(32)


# =============================================================================
# Google OAuth
# =============================================================================

@router.get("/google/login")
async def google_login(user_id: str = Query(..., description="User identifier")):
    """Initiate Google OAuth flow."""
    state = generate_state()
    oauth_states[state] = {"user_id": user_id, "provider": "google"}
    
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile https://www.googleapis.com/auth/calendar https://www.googleapis.com/auth/calendar.events",
        "access_type": "offline",
        "prompt": "consent",
        "state": state
    }
    
    auth_url = f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"
    return RedirectResponse(url=auth_url)


@router.get("/google/callback")
async def google_callback(
    code: str = Query(None),
    state: str = Query(None),
    error: str = Query(None)
):
    """Handle Google OAuth callback."""
    if error:
        raise HTTPException(status_code=400, detail=f"OAuth error: {error}")
    
    if not state or state not in oauth_states:
        raise HTTPException(status_code=400, detail="Invalid state parameter")
    
    state_data = oauth_states.pop(state)
    user_id = state_data["user_id"]
    
    # Exchange code for tokens
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "code": code,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code"
            }
        )
    
    if response.status_code != 200:
        raise HTTPException(status_code=400, detail="Failed to exchange code for token")
    
    tokens = response.json()
    
    # Store tokens in Redis
    token_store = get_token_store()
    await token_store.store_google_token(
        user_id,
        {
            "access_token": tokens["access_token"],
            "refresh_token": tokens.get("refresh_token"),
            "token_type": tokens.get("token_type", "Bearer"),
            "expires_at": (datetime.now(timezone.utc) + timedelta(seconds=tokens.get("expires_in", 3600))).isoformat(),
            "scope": tokens.get("scope")
        },
        expires_in=tokens.get("expires_in", 3600)
    )
    
    # Redirect to frontend with success
    return RedirectResponse(url=f"{settings.frontend_url}?auth=google&status=success")


@router.post("/google/refresh")
async def refresh_google_token(user_id: str):
    """Refresh Google access token."""
    token_store = get_token_store()
    tokens = await token_store.get_google_token(user_id)
    
    if not tokens or not tokens.get("refresh_token"):
        raise HTTPException(status_code=401, detail="No refresh token available")
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "refresh_token": tokens["refresh_token"],
                "grant_type": "refresh_token"
            }
        )
    
    if response.status_code != 200:
        await token_store.delete_google_token(user_id)
        raise HTTPException(status_code=401, detail="Failed to refresh token")
    
    new_tokens = response.json()
    
    await token_store.store_google_token(
        user_id,
        {
            "access_token": new_tokens["access_token"],
            "refresh_token": tokens["refresh_token"],  # Google doesn't always return new refresh token
            "token_type": new_tokens.get("token_type", "Bearer"),
            "expires_at": (datetime.now(timezone.utc) + timedelta(seconds=new_tokens.get("expires_in", 3600))).isoformat(),
            "scope": new_tokens.get("scope")
        },
        expires_in=new_tokens.get("expires_in", 3600)
    )
    
    return {"status": "success", "message": "Token refreshed"}


@router.delete("/google/logout")
async def google_logout(user_id: str):
    """Disconnect Google account."""
    token_store = get_token_store()
    await token_store.delete_google_token(user_id)
    return {"status": "success", "message": "Google account disconnected"}


# =============================================================================
# Auth Status
# =============================================================================

@router.get("/status")
async def auth_status(user_id: str):
    """Check authentication status for a user."""
    token_store = get_token_store()
    
    google_connected = await token_store.has_google_token(user_id)
    
    return {
        "user_id": user_id,
        "google": {
            "connected": google_connected
        }
    }
