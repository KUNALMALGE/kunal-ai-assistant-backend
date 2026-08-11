"""
Kunal AI Assistant - Backend
Phase 1: text-in, text-out AI chat (Groq / Llama 3.3 70B)
Phase 2: /command - classifies intent into call / sms / open_app / chat
Phase 3: adds call_contact, play_spotify, play_youtube, set_alarm,
         open_settings_panel. Also deployable to a cloud host (see README)
         so the phone doesn't need the laptop running.

Run locally with:  uvicorn main:app --reload --host 0.0.0.0 --port 8000
"""

import os
import json
import re
import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from openai import OpenAI

# ---- Setup ----------------------------------------------------------------

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
if not GROQ_API_KEY:
    raise RuntimeError("GROQ_API_KEY is not set. Copy .env.example to .env and add your key.")

client = OpenAI(api_key=GROQ_API_KEY, base_url="https://api.groq.com/openai/v1")
MODEL_NAME = "llama-3.3-70b-versatile"

# Optional - these features gracefully explain themselves if not configured.
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

app = FastAPI(title="Kunal AI Assistant Backend")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ---- Schema -----------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str

class ChatResponse(BaseModel):
    reply: str

class CommandResponse(BaseModel):
    action: str
    phone_number: str | None = None
    message: str | None = None
    app_name: str | None = None
    contact_name: str | None = None
    spotify_uri: str | None = None
    youtube_video_id: str | None = None
    alarm_hour: int | None = None
    alarm_minute: int | None = None
    settings_panel: str | None = None   # "wifi" | "bluetooth" | "display"
    reply: str

# ---- Routes -----------------------------------------------------------------

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="message cannot be empty")
    try:
        result = client.chat.completions.create(
            model=MODEL_NAME, messages=[{"role": "user", "content": req.message}]
        )
        reply_text = result.choices[0].message.content or "Sorry, I didn't get a response."
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI request failed: {e}")
    return ChatResponse(reply=reply_text)


COMMAND_SYSTEM_PROMPT = """You are a JSON-only intent classifier for a mobile assistant app called Kunal AI Assistant.

Respond with ONLY a valid JSON object, no other text, no markdown fences, matching exactly:

{
  "action": "call" | "call_contact" | "sms" | "open_app" | "play_spotify" | "play_youtube" | "set_alarm" | "open_settings_panel" | "chat",
  "phone_number": string or null,
  "message": string or null,
  "app_name": string or null,
  "contact_name": string or null,
  "song_query": string or null,
  "video_query": string or null,
  "alarm_hour": number or null,
  "alarm_minute": number or null,
  "settings_panel": "wifi" | "bluetooth" | "display" or null,
  "reply": string
}

Rules:
- "call": user gave an actual phone number (digits only in phone_number, strip spaces/dashes/plus).
- "call_contact": user named a person instead of a number (e.g. "call mom", "call Rahul", "call Sanya"). Put the name in contact_name exactly as they said it (don't alter capitalization or spelling).
- "sms": user wants to text someone. phone_number digits only, message is the text body. If no message content given, use "chat" and ask what to say.
- "open_app": user wants to SIMPLY open an app with nothing more specified - no song, no video, no search term. Put whatever they called it in app_name exactly as said. Do not restrict to a fixed list, the phone matches it against installed apps.
- "play_spotify": user wants to play a specific song/artist/playlist on Spotify - this takes PRIORITY over open_app whenever the message mentions both opening Spotify AND a song/artist (e.g. "open spotify and play believer" -> action is play_spotify, NOT open_app). Put only the song/artist search text in song_query (e.g. "believer", not "open spotify and play believer").
- "play_youtube": user wants to play a specific video on YouTube - same priority rule as above (e.g. "open youtube and play despacito" -> action is play_youtube, NOT open_app). Put only the search text in video_query.
- "set_alarm": user wants an alarm set. Extract alarm_hour (0-23) and alarm_minute (0-59).
- "open_settings_panel": user wants to change Wi-Fi, Bluetooth, or brightness/display. settings_panel must be "wifi", "bluetooth", or "display". IMPORTANT: explain in reply that Android does not allow apps to silently toggle these for privacy reasons since Android 10 - you're opening the settings screen for them to tap.
- "chat": anything else - normal conversation, questions, or anything unsupported. Explain limitations honestly in reply.
- "reply" is ALWAYS a short natural spoken confirmation.
- Output ONLY the JSON object.

Examples:
"open spotify" -> {"action":"open_app","app_name":"spotify",...}
"open spotify and play shape of you" -> {"action":"play_spotify","song_query":"shape of you",...}
"play believer on spotify" -> {"action":"play_spotify","song_query":"believer",...}
"open youtube" -> {"action":"open_app","app_name":"youtube",...}
"open youtube and play the new trailer" -> {"action":"play_youtube","video_query":"the new trailer",...}
"call sanya" -> {"action":"call_contact","contact_name":"sanya",...}
"""

def _extract_json(text: str) -> dict:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(json)?", "", cleaned).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()
    return json.loads(cleaned)

def _spotify_search(query: str) -> tuple[str | None, str | None]:
    """Client Credentials flow - searches Spotify's catalog, no user login needed.
    Returns (spotify:track:<id> URI or None, error message or None)."""
    if not (SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET):
        return None, "SPOTIFY_CLIENT_ID or SPOTIFY_CLIENT_SECRET env var is missing on the server."
    try:
        token_resp = requests.post(
            "https://accounts.spotify.com/api/token",
            data={"grant_type": "client_credentials"},
            auth=(SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET),
            timeout=10,
        )
        if token_resp.status_code != 200:
            return None, f"Spotify token request returned {token_resp.status_code}: {token_resp.text[:200]}"
        try:
            token_json = token_resp.json()
        except ValueError:
            return None, f"Spotify token response wasn't JSON (status {token_resp.status_code}): {token_resp.text[:200]}"
        token = token_json.get("access_token")
        if not token:
            return None, f"Spotify token missing from response: {token_json}"

        search_resp = requests.get(
            "https://api.spotify.com/v1/search",
            params={"q": query, "type": "track", "limit": 1},
            headers={"Authorization": f"Bearer {token}"},
            timeout=10,
        )
        if search_resp.status_code != 200:
            return None, f"Spotify search returned {search_resp.status_code}: {search_resp.text[:200]}"
        try:
            search_json = search_resp.json()
        except ValueError:
            return None, f"Spotify search response wasn't JSON (status {search_resp.status_code}): {search_resp.text[:200]}"
        items = search_json.get("tracks", {}).get("items", [])
        if not items:
            return None, f"No Spotify track found for '{query}'."
        return items[0]["uri"], None
    except Exception as e:
        return None, f"Spotify request error: {type(e).__name__}: {e}"

def _youtube_search(query: str) -> tuple[str | None, str | None]:
    """Returns (YouTube video ID or None, error message or None)."""
    if not YOUTUBE_API_KEY:
        return None, "YOUTUBE_API_KEY env var is missing on the server."
    try:
        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={"part": "id", "q": query, "type": "video", "maxResults": 1, "key": YOUTUBE_API_KEY},
            timeout=10,
        )
        if resp.status_code != 200:
            return None, f"YouTube search returned {resp.status_code}: {resp.text[:200]}"
        try:
            resp_json = resp.json()
        except ValueError:
            return None, f"YouTube response wasn't JSON (status {resp.status_code}): {resp.text[:200]}"
        items = resp_json.get("items", [])
        if not items:
            return None, f"No YouTube video found for '{query}'."
        return items[0]["id"]["videoId"], None
    except Exception as e:
        return None, f"YouTube request error: {type(e).__name__}: {e}"

def _youtube_search(query: str) -> tuple[str | None, str | None]:
    """Returns (YouTube video ID or None, error message or None)."""
    if not YOUTUBE_API_KEY:
        return None, "YOUTUBE_API_KEY env var is missing on the server."
    try:
        resp = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={"part": "id", "q": query, "type": "video", "maxResults": 1, "key": YOUTUBE_API_KEY},
            timeout=10,
        )
        print(f"[youtube search] status={resp.status_code} body={resp.text[:300]}")
        resp_json = resp.json()
        items = resp_json.get("items", [])
        if not items:
            return None, f"No YouTube video found for '{query}'. Response: {resp_json.get('error', resp_json)}"
        return items[0]["id"]["videoId"], None
    except Exception as e:
        print(f"[youtube search] exception: {e}")
        return None, f"YouTube request error: {e}"

@app.post("/command", response_model=CommandResponse)
def command(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="message cannot be empty")

    try:
        result = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": COMMAND_SYSTEM_PROMPT},
                {"role": "user", "content": req.message},
            ],
            temperature=0,
        )
        raw = result.choices[0].message.content or "{}"
        parsed = _extract_json(raw)
    except json.JSONDecodeError:
        return CommandResponse(action="chat", reply="Sorry, I didn't quite catch that. Could you rephrase?")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI request failed: {e}")

    action = parsed.get("action", "chat")
    reply = parsed.get("reply", "Okay.")
    spotify_uri = None
    youtube_video_id = None

    if action == "play_spotify":
        song_query = parsed.get("song_query")
        spotify_error = "No song query was extracted."
        if song_query:
            spotify_uri, spotify_error = _spotify_search(song_query)
        if not spotify_uri:
            action = "chat"
            reply = f"Spotify issue: {spotify_error}"

    if action == "play_youtube":
        video_query = parsed.get("video_query")
        youtube_error = "No video query was extracted."
        if video_query:
            youtube_video_id, youtube_error = _youtube_search(video_query)
        if not youtube_video_id:
            action = "chat"
            reply = f"YouTube issue: {youtube_error}"

    return CommandResponse(
        action=action,
        phone_number=parsed.get("phone_number"),
        message=parsed.get("message"),
        app_name=parsed.get("app_name"),
        contact_name=parsed.get("contact_name"),
        spotify_uri=spotify_uri,
        youtube_video_id=youtube_video_id,
        alarm_hour=parsed.get("alarm_hour"),
        alarm_minute=parsed.get("alarm_minute"),
        settings_panel=parsed.get("settings_panel"),
        reply=reply,
    )