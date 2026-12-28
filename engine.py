import re
import requests
import pyttsx3
import threading
import time

HUD_URL = "http://127.0.0.1:5000/state"

FOLLOW_UP = 10  # seconds after Jarvis speaks when his name is not needed
_last_spoke = float("-inf")
_speak_lock = threading.Lock()  # a reminder can come due while Jarvis is talking
announcing = False  # True while a reminder is read out

# Shared queue for commands coming in from the HUD browser input
_hud_input_queue = []
_hud_input_lock = threading.Lock()

def push_hud_input(text):
    """Called by hud_server when a command is submitted via the browser UI."""
    with _hud_input_lock:
        _hud_input_queue.append(text)

def pop_hud_input():
    """Returns the oldest command typed in the HUD, or None."""
    with _hud_input_lock:
        return _hud_input_queue.pop(0) if _hud_input_queue else None

def hud_input_waiting():
    return bool(_hud_input_queue)

def is_yes(text):
    """True only when the reply starts with a clear yes and takes nothing back."""
    text = text.strip().lower()
    return bool(re.match(r"(jarvis\W+)?(yes|confirm)\b", text)) and not re.search(r"\b(no|not|don'?t|wait|stop|cancel)\b", text)

def says_name(text):
    """True when Jarvis is named, including common mishearings."""
    return bool(re.search(r"\bj(ar|er|a)vis?\b", text.lower()))

def wants_quiet(text):
    """True when Jarvis is told to stop talking."""
    return bool(re.search(r"\b(be|keep|stay) (quiet|silent)\b|\bshut (the \w+ )?up\b|\bstop talking\b"
                          r"|^\W*(jarvis\W+)?quiet", text.lower()))

def is_filler(text):
    """True when the words need no reply, such as "uh" or "okay, good"."""
    return bool(re.fullmatch(r"\W*((u+h+|u+m+|h+m+|mm+|ok(ay)?|good|cool|nice|great|al+ ?right|right)\b\W*)+", text.lower()))

def report_state(status, **details):
    """Sends current Jarvis state to the HUD; text already on screen stays unless replaced."""
    try:
        requests.post(HUD_URL, json={"status": status, **details}, timeout=0.08)
    except:
        pass

def speak(text):
    """Converts text to speech with thread-safe initialization."""
    global _last_spoke
    with _speak_lock:
        print(f"\nJarvis: {text}")
        report_state("speaking", text=text)
        _say_aloud(text)
        _last_spoke = time.monotonic()

def _say_aloud(text):
    try:
        engine = pyttsx3.init()
        engine.setProperty('rate', 145)
        engine.setProperty('volume', 1.0)

        voices = engine.getProperty('voices')
        for voice in voices:
            if "david" in voice.name.lower() or "zira" not in voice.name.lower():
                engine.setProperty('voice', voice.id)
                break

        engine.say(text)
        engine.runAndWait()
        print("DEBUG: TTS Finished Speaking.")
    except Exception as e:
        print(f"TTS Error: {e}")

import speech_recognition as sr

def listen():
    """
    Accepts commands from either:
      1. Microphone (using SpeechRecognition)
      2. The HUD browser UI (submitted via the /input endpoint)
    Runs a background thread waiting for voice input while polling
    for HUD input simultaneously.
    """
    report_state("listening")
    print("\n" + "─" * 50)
    print("  🎤  LISTENING (Speak now, or use the HUD browser) ...")
    print("─" * 50)

    spoke_before = _last_spoke
    in_conversation = time.monotonic() - spoke_before < FOLLOW_UP
    query_result = [None]
    done = threading.Event()

    def mic_thread():
        recognizer = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                # Listen for speech
                audio = recognizer.listen(source, timeout=8, phrase_time_limit=15)
                text = recognizer.recognize_google(audio)
                if text:
                    query_result[0] = text
        except sr.WaitTimeoutError:
            pass # No speech detected
        except sr.UnknownValueError:
            print("  [Mic] Could not understand audio")
        except sr.RequestError as e:
            print(f"  [Mic] Service error: {e}")
        except Exception as e:
            print(f"  [Mic] Microphone error: {e}")
            # Keep listen() open for HUD input instead of spinning on a broken mic
            done.wait(timeout=10)
        finally:
            done.set()

    t = threading.Thread(target=mic_thread, daemon=True)
    t.start()

    # Poll every 100ms for either microphone input or HUD input
    while not done.is_set():
        query = pop_hud_input()
        if query:
            done.set()
            print(f"\n  [HUD Input] Anointed typed: {query}")
            report_state("recognizing", said=query, text="")
            return query.lower()
        done.wait(timeout=0.1)

    # Check if we got something from the microphone
    query = query_result[0]
    if announcing or _last_spoke != spoke_before:
        query = None  # the microphone heard a reminder being read out
    if not query or not (in_conversation or says_name(query)):
        report_state("idle")
        return "none"

    print(f"\n  Anointed said: {query}")
    report_state("recognizing", said=query, text="")
    return query.lower()

