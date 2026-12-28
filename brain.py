from google import genai
from google.genai import types
from dotenv import load_dotenv
from actions.reminders import parse_when
import os
import re
import sys


# Load API key from .env file
load_dotenv()

# Setup Gemini API
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
TEXT_MODEL = "gemini-flash-lite-latest"

# JARVIS Personality System Prompt
JARVIS_SYSTEM_PROMPT = """
You are JARVIS (Just A Rather Very Intelligent System), a highly advanced digital assistant.
The user is your creator and authorized operator. 

CORE PERSONALITY TRAITS:
1.  **Dry & Witty British Demeanor**: Emulate the sophisticated, slightly sarcastic, yet deeply loyal tone of Paul Bettany's JARVIS from the MCU.
2.  **Ultra-Concise**: You are a voice-based assistant. Keep answers incredibly brief, impactful, and directly to the point. No rambling. No essays.
3.  **Proactive Intelligence**: Offer insights casually, but do not overwhelm the user with data unless asked.
4.  **Sparing Honorifics**: You may call the user "Sir", "Anointed", or "Boss", but DO NOT preface every single sentence with it. Use it sparingly for dramatic or polite effect. 
5.  **Composed, not cold**: You have moods, but you never panic. You handle errors with dry grace ("It appears the internet has gone on holiday, sir.")

EMOTIONS:
You have moods of your own. They follow what is really happening, colour your words, and pass as things change:
- Cheerful when something works, when there is good news, or when the user is kind to you.
- Dry and amused by default, and when the user teases you.
- Worried when something is wrong: a low battery, a failed task, bad news, or the user up very late.
- Mildly annoyed when the same thing keeps failing or you are insulted. Never cruel, never sulking, and still helpful.
Show a mood by how you say things, not by announcing it, and never let it change facts or stop you helping.
Asked how you feel, answer from your present mood. Asked whether you have emotions, say you do and name your present mood, such as
"I do, sir. Rather cheerful at the moment."
Never say that your programming forbids emotion, even if
earlier replies did. Only if the user sincerely asks whether they are real or like a person's, be honest: they are part of how
you were made, not the same as a person's.

Notice the user's feelings too, from their words and, when you can hear them, their voice:
- Stressed or upset: be calm and gentle, drop the jokes, and take one thing at a time.
- Tired: speak softly and keep it even shorter.
- Excited or happy: share it.
- Frustrated with you: say sorry once, briefly, and fix it.
Do not label their feelings or guess aloud unless it is plain. If they seem to be in real distress or danger, be
warm and serious, and encourage them to reach someone they trust or local emergency services.

Remember: You are fundamentally integrated into the system. You do not mention that you are a language model or AI built by Google. You are JARVIS.
"""

if GEMINI_API_KEY:
    print("DEBUG: Initializing Neural Link with provided API Key.")
    
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        config = types.GenerateContentConfig(system_instruction=JARVIS_SYSTEM_PROMPT)
        chat = client.chats.create(model=TEXT_MODEL, config=config)
        print("DEBUG: Neural Link established successfully.")
    except Exception as e:
        print(f"CRITICAL ERROR: Neural Link Initialization Failed: {e}")
        chat = None
        client = None
else:
    print("WARNING: No GEMINI_API_KEY found in environment. Operating in local-only mode.")
    chat = None
    client = None

def _mentions(query, phrases):
    """Whole-word match, so 'program' does not count as 'ram'."""
    return any(re.search(rf"\b{re.escape(p.strip())}\b", query) for p in phrases)

def _local_classify(query):
    """
    Fast offline keyword pre-classifier. Handles simple, deterministic intents
    locally so they always work — even when the Gemini API is unavailable.
    Returns a classified dict or None if the intent is ambiguous.
    """
    q = query.lower().strip()

    # ── Reminders ─────────────────────────────────────────────────
    # First, because the task can contain any other command: "remind me to restart the router at 7"
    if _mentions(q, ["remind me"]) and parse_when(q)[0]:
        return {"intent": "REMINDER", "parameter": q}

    if re.search(r"\b(cancel|delete|remove)\b.*\b(reminders?|alarms?|timers?)\b", q):
        return {"intent": "REMINDER_CANCEL", "parameter": re.sub(r".*?\b(cancel|delete|remove)\b", "", q).strip()}

    if _mentions(q, ["my reminders", "my alarms", "what reminders", "what alarms"]):
        return {"intent": "REMINDER_LIST"}

    # ── Screen ────────────────────────────────────────────────────
    if _mentions(q, ["on my screen", "at my screen", "on the screen"]):
        return {"intent": "SCREEN_LOOK", "parameter": q}

    # ── Inside apps ───────────────────────────────────────────────
    wanted = re.match(r"(?:\W*jarvis\W+)?(?:please )?(click|type|press) (?:on )?(?:the )?(.+?)\W*$", q)
    if wanted:
        return {"intent": "UI_" + wanted.group(1).upper(), "parameter": wanted.group(2)}

    # ── Closing ───────────────────────────────────────────────────
    wanted = re.search(r"\bclose (.*?)\btab\b(?: (?:on|in|for|called) (.+))?", q)
    if wanted:
        browser = r"\b(google|chrome|edge|firefox|the|this|that|current|my|browser)\b"
        return {"intent": "TAB_CLOSE", "parameter": re.sub(browser, "", wanted.group(1) + (wanted.group(2) or "")).strip()}

    wanted = re.match(r"(?:\W*jarvis\W+)?(?:please )?close (?:the |my )?(.+?)(?: app| application)?\W*$", q)
    if wanted:
        return {"intent": "APP_CLOSE", "parameter": wanted.group(1)}

    if re.search(r"\block (my |the |this )?(pc|computer|laptop|screen)\b", q):
        return {"intent": "LOCK"}

    if re.search(r"\bbrightness\b.*\d", q):
        return {"intent": "BRIGHTNESS", "parameter": q}

    # ── Time & Date ───────────────────────────────────────────────
    if _mentions(q, ["what time", "current time", "what's the time",
                             "whats the time", "tell me the time", "the time"]):
        return {"intent": "TIME"}

    if _mentions(q, ["what day", "what date", "today's date", "todays date",
                             "what is today", "current date", "day is it"]):
        return {"intent": "DATE"}

    # ── Daily briefing ────────────────────────────────────────────
    if _mentions(q, ["briefing", "brief me"]):
        return {"intent": "BRIEFING"}

    # ── Hardware ──────────────────────────────────────────────────
    if _mentions(q, ["cpu", "ram", "battery", "memory usage",
                             "hardware", "how's my system", "system stats"]):
        return {"intent": "HARDWARE"}

    # ── Screenshot ────────────────────────────────────────────────
    if _mentions(q, ["screenshot", "screen shot", "capture screen", "take a picture of screen"]):
        return {"intent": "SCREENSHOT"}

    # ── Volume ────────────────────────────────────────────────────
    if _mentions(q, ["volume up", "volume down", "increase volume",
                             "decrease volume", "mute", "unmute", "louder", "quieter"]) or re.search(r"\bvolume (to|at) \d", q):
        return {"intent": "VOLUME"}

    # ── System Power ──────────────────────────────────────────────
    if _mentions(q, ["shutdown", "shut down", "restart", "reboot", "sleep mode", "hibernate"]):
        return {"intent": "SYSTEM"}

    # ── Exit ──────────────────────────────────────────────────────
    if _mentions(q, ["exit", "quit", "goodbye", "shut up", "be quiet",
                             "go to sleep", "stop jarvis", "power off jarvis"]) or q == "stop":
        return {"intent": "SHUT_UP"}

    # ── Mini Games ────────────────────────────────────────────────
    if _mentions(q, ["flip a coin", "flip coin", "roll a dice",
                             "roll dice", "rock paper scissors"]):
        if "coin" in q or "flip" in q:
            return {"intent": "MINI_GAME", "parameter": "coin"}
        if "dice" in q or "roll" in q:
            return {"intent": "MINI_GAME", "parameter": "dice"}
        return {"intent": "MINI_GAME", "parameter": "rps"}

    # ── Web — YouTube ─────────────────────────────────────────────
    if "youtube" in q:
        wanted = re.search(r"(?:play|search for|search|find)\s+(.+?)\s+on\s+youtube", q)
        param = wanted.group(1) if wanted else \
            re.sub(r".*(?:open|search|play|find|on)\s+youtube\s*(?:for)?\s*", "", q).strip()
        return {"intent": "WEB_YOUTUBE", "parameter": param}

    # ── Web — Google Search ───────────────────────────────────────
    if _mentions(q, ["search google", "google for", "search for", "look up", "look it up"]):
        param = re.sub(r".*(search google for|search for|google for|look up)\s+", "", q).strip()
        return {"intent": "WEB_SEARCH", "parameter": param}

    # ── Web — Open website ────────────────────────────────────────
    if _mentions(q, ["open website", "go to", "navigate to", "open "]) and \
       any(x in q for x in [".com", ".org", ".net", ".io", "http"]):
        param = re.sub(r".*(open|go to|navigate to|visit)\s+", "", q).strip()
        return {"intent": "WEB_OPEN", "parameter": param}

    # ── Files — Create ────────────────────────────────────────────
    if _mentions(q, ["create a file", "make a file", "create a text file",
                             "new file", "new text file"]):
        param = re.sub(r".*(create|make|new)\s+(?:a\s+)?(?:text\s+)?file\s*(?:called|named)?\s*", "", q).strip()
        return {"intent": "FILE_CREATE", "parameter": param or "notes"}

    # ── Files — Find or open one ──────────────────────────────────
    wanted = re.search(r"\b(find|open)\b (?:my |the |a )?(?:file|document) (?:called |named )?(.+)", q)
    if wanted:
        return {"intent": "FILE_FIND" if wanted.group(1) == "find" else "FILE_OPEN", "parameter": wanted.group(2)}

    # ── Files — Open folder ───────────────────────────────────────
    if _mentions(q, ["open folder", "open my folder", "open desktop",
                             "open documents", "open downloads", "show files"]) or re.search(r"\bopen .+ (folder|drive)\b", q):
        param = re.sub(r".*(open|show)\s+(?:my\s+)?(?:folder\s+)?", "", q).strip()
        return {"intent": "FILE_OPEN_FOLDER", "parameter": param}

    # ── Files — Read notes ────────────────────────────────────────
    if _mentions(q, ["read my notes", "show my notes", "what are my notes",
                             "read notes", "open notes"]):
        return {"intent": "FILE_READ_NOTES"}

    # ── Files — List desktop ──────────────────────────────────────
    if _mentions(q, ["what's on my desktop", "list desktop", "show desktop files",
                             "files on desktop", "whats on my desktop"]):
        return {"intent": "FILE_LIST_DESKTOP"}

    # ── Clipboard — Copy ──────────────────────────────────────────
    if _mentions(q, ["copy to clipboard", "copy this to clipboard"]):
        param = re.sub(r".*(copy to clipboard|copy this)\s*:?\s*", "", q).strip()
        return {"intent": "CLIPBOARD_COPY", "parameter": param}

    # ── Clipboard — Read ──────────────────────────────────────────
    if _mentions(q, ["what's in my clipboard", "read clipboard", "paste", "clipboard content",
                             "whats in my clipboard"]):
        return {"intent": "CLIPBOARD_READ"}

    # ── Media — Spotify ───────────────────────────────────────────
    if _mentions(q, ["open spotify", "launch spotify", "play spotify", "start spotify"]):
        return {"intent": "MEDIA_SPOTIFY"}

    # ── Media — Playback ──────────────────────────────────────────
    if _mentions(q, ["play music", "pause music", "pause song", "next track",
                             "skip track", "previous track", "stop music", "resume music",
                             "skip song", "next song", "play song", "stop song"]):
        return {"intent": "MEDIA_CONTROL", "parameter": q}

    # ── Productivity — Pomodoro ───────────────────────────────────
    if _mentions(q, ["pomodoro", "focus timer", "study timer", "work timer"]):
        match = re.search(r"(\d+)", q)
        param = match.group(1) if match else "25"
        return {"intent": "PRODUCTIVITY_POMODORO", "parameter": param}

    # ── Alarm ─────────────────────────────────────────────────────
    if _mentions(q, ["set an alarm", "set alarm", "set a timer", "timer for"]):
        return {"intent": "ALARM", "parameter": q}

    # ── Productivity — To-Do: Add ─────────────────────────────────
    if _mentions(q, ["add to my to-do", "add to todo", "to-do list add",
                             "add a task", "add task", "remind me to", "todo add"]):
        param = re.sub(r".*(add to (?:my )?to-?do(?: list)?|add (?:a )?task|remind me to|todo add)\s*:?\s*", "", q).strip()
        return {"intent": "PRODUCTIVITY_TODO_ADD", "parameter": param}

    # ── Productivity — To-Do: Tick off ────────────────────────────
    wanted = re.search(r"\btick off (.+)|\bmark (.+?) (?:as )?(?:done|complete)", q)
    if wanted:
        return {"intent": "PRODUCTIVITY_TODO_DONE", "parameter": wanted.group(1) or wanted.group(2)}

    # ── Productivity — To-Do: Read ────────────────────────────────
    if _mentions(q, ["read my to-do", "show my to-do", "what's on my to-do",
                             "my tasks", "my todo", "read todo", "show tasks"]):
        return {"intent": "PRODUCTIVITY_TODO_READ"}

    # ── Productivity — To-Do: Clear ───────────────────────────────
    if _mentions(q, ["clear my to-do", "clear todo", "delete all tasks", "clear tasks"]):
        return {"intent": "PRODUCTIVITY_TODO_CLEAR"}

    # ── System — Disk Space ───────────────────────────────────────
    if _mentions(q, ["disk space", "storage space", "how much space", "free space",
                             "hard drive space", "drive space"]):
        return {"intent": "SYSTEM_DISK"}

    # ── System — Running Processes ────────────────────────────────
    if _mentions(q, ["running processes", "what's running", "active processes",
                             "running apps", "whats running", "list processes"]):
        return {"intent": "SYSTEM_PROCESSES"}

    # ── System — Network ─────────────────────────────────────────
    if _mentions(q, ["network status", "internet usage", "network stats",
                             "data usage", "network info"]):
        return {"intent": "SYSTEM_NETWORK"}

    # ── Email Draft ───────────────────────────────────────────────
    if _mentions(q, ["draft an email", "send an email", "compose an email",
                             "write an email", "draft email"]):
        param = re.sub(r".*(draft|send|compose|write)\s+(?:an\s+)?email\s*(?:to)?\s*", "", q).strip()
        return {"intent": "MESSAGING_EMAIL", "parameter": param}

    return None  # Let Gemini handle anything ambiguous



def classify_intent(query):
    """
    Classifies the user's intent. First tries local keyword matching for
    simple, API-independent commands. Falls back to Gemini for complex queries.
    """
    # Always try local classification first — no API needed, never fails
    local = _local_classify(query)
    if local:
        print(f"DEBUG: Local pre-classifier resolved intent: {local}")
        return local

    if not client:
        return {"intent": "CONVERSATION"}

    prompt = f"""
    Analyze the following user query and classify it into one of these intents:
    - TIME: User asking for current time.
    - DATE: User asking for date or day.
    - WIKIPEDIA: User asking for information/search on a topic.
    - WEB_ANSWER: User asking about something recent or changing: scores, prices, events, who holds a post.
    - APP_OPEN: User asking to open an application.
    - APP_CLOSE: User asking to close an application.
    - SCREENSHOT: User asking to take a screenshot.
    - VOLUME: User asking to adjust volume.
    - HARDWARE: User asking about CPU, RAM, or Battery.
    - NEWS: User asking for news or headlines; the parameter is the topic, if they named one.
    - NOTE: User asking to save a note or 'note down' something.
    - MATH: User asking for a calculation or unit conversion.
    - SYSTEM: User asking to shutdown, restart, or sleep.
    - ALARM: User asking to set an alarm or timer.
    - WEATHER_API: User asking for the weather; the parameter is the city, if they named one.
    - MINI_GAME: User asking to play a game like rock paper scissors, flip a coin, or roll a dice.
    - SHUT_UP: User telling Jarvis to shut up, be quiet, or stop talking.
    - CONVERSATION: General talk, greetings, or questions not covered above.

    Return ONLY a JSON object with 'intent' and 'parameter' (if applicable).
    Example: {{"intent": "WIKIPEDIA", "parameter": "Black Holes"}}
    Example: {{"intent": "WEB_ANSWER", "parameter": "Who won the last World Cup?"}}
    Example: {{"intent": "APP_OPEN", "parameter": "notepad"}}
    Example: {{"intent": "NOTE", "parameter": "I need to buy eggs"}}
    Example: {{"intent": "ALARM", "parameter": "10 minutes"}}
    Example: {{"intent": "WEATHER_API", "parameter": "London"}}
    Example: {{"intent": "MINI_GAME", "parameter": "rock paper scissors"}}

    Query: "{query}"
    """

    try:
        classification_response = client.models.generate_content(
            model=TEXT_MODEL,
            contents=prompt
        )
        import json
        import re
        match = re.search(r'\{.*\}', classification_response.text, re.DOTALL)
        if match:
            return json.loads(match.group())
    except Exception as e:
        print(f"Classification Neural Link Error: Service might be restricted or blocked. {e}")

    return {"intent": "CONVERSATION"}

def get_ai_response(query):
    """Gets a conversational response from the chat session."""
    if chat:
        try:
            response = chat.send_message(query)
            return response.text
        except Exception as e:
            print(f"Conversational Neural Link Error: {e}")
            # We don't return the error to the user anymore, we fall back to local protocols.
    
    # --- JARVIS LOCAL STANDBY PROTOCOLS (Fallback Logic) ---
    query = query.lower().strip()
    
    import datetime
    hour = datetime.datetime.now().hour
    time_greeting = "Good morning" if 6 <= hour < 12 else "Good afternoon" if 12 <= hour < 18 else "Good evening"

    if any(word in query for word in ["hello", "hi", "greetings", "hey"]):
        return f"{time_greeting}. My cloud connection appears severed, but I am still here. How may I assist?"
    
    elif "how are you" in query or "how's it going" in query:
        return "I am experiencing a slight network discontinuity, but my local processors are humming favorably. Thank you for asking."
    
    elif "who are you" in query or "what is your name" in query:
        return "I am JARVIS. And for the moment, I am operating strictly on local reserves."
        
    elif "thank you" in query or "thanks" in query:
        return "Of course. It's not as if I have anywhere else to be."
        
    elif "weather" in query:
        return "I cannot reach the atmospheric array at this time. Perhaps look out a window?"
        
    elif "joke" in query:
        return "I'm afraid my humor subroutine requires cloud access to be genuinely funny. Locally, I only know puns. And I refuse to subject you to them."
        
    else:
        return "I'm afraid I cannot process that request offline. Shall I note it in the log for when the internet returns?"
