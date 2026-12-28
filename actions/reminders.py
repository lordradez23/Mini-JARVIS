"""Reminders, alarms and focus timers. They are kept on disk, so a restart does not lose them."""
import datetime
import json
import os
import re
import threading
import time

import winsound

FILE = "jarvis_reminders.json"
_lock = threading.RLock()
_thread = None

_UNITS = {"s": "seconds", "m": "minutes", "h": "hours", "d": "days"}
_DURATION = r"(?:(\d+(?:\.\d+)?|half an?(?=\s)|an?(?=\s))[\s-]*(s|sec|m|min|h|hr|d)(?:ond|ute|our|ay)?s?\b)"
_DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _cut(pattern, text):
    """The first match, and the text without it."""
    match = re.search(pattern, text, re.I)
    return match, (text[:match.start()] + " " + text[match.end():]) if match else text


def parse_when(text, now=None):
    """Finds a time in plain words. Returns it, or None, and the words that are left."""
    now = now or datetime.datetime.now()

    def after(match):
        delay = datetime.timedelta()
        for amount, unit in re.findall(_DURATION, match.group(), re.I):
            number = 0.5 if amount.lower().startswith("half") else 1 if amount.lower() in ("a", "an") else float(amount)
            delay += datetime.timedelta(**{_UNITS[unit[0].lower()]: number})
        if match.group().lower().endswith("and a half"):
            delay += datetime.timedelta(**{_UNITS[unit[0].lower()]: 0.5})
        return now + delay

    several = rf"{_DURATION}(?:\s*(?:,|and)?\s*{_DURATION})*(?:\s+and a half\b)?"
    match, rest = _cut(rf"\b(?:in|after|for)\s+{several}", text)
    if match:
        return after(match), rest

    day, rest = _cut(r"\b(?:on\s+)?(\d{4}-\d\d-\d\d|today|tonight|tomorrow|" + "|".join(_DAYS) + r")\b", rest)
    clock, rest = _cut(r"\b(?:(?:at|by|for)\s+)?(?:(?P<h>\d{1,2}):(?P<m>\d\d)(?::\d\d)?\s*(?P<half>[ap]\.?m\b\.?)?"
                       r"|(?P<h2>\d{1,2})\s*(?P<half2>[ap]\.?m\b\.?)|(?P<word>noon|midnight)\b)"
                       r"|\b(?:at|by|for)\s+(?P<h3>\d{1,2})(?:\s*o'?clock)?(?![\w%:-])", rest)
    if not day and not clock:
        match, rest = _cut(rf"\b{several}", text)  # "a 10 minute timer"
        return (after(match), rest) if match else (None, text)

    word = day.group(1).lower() if day else ""
    try:
        if word[:1].isdigit():
            date = datetime.date.fromisoformat(word)
        elif word in _DAYS:
            date = now.date() + datetime.timedelta((_DAYS.index(word) - now.weekday()) % 7)
        else:
            date = now.date() + datetime.timedelta(word == "tomorrow")
        if not clock:
            hours, minute = [20 if word == "tonight" else 9], 0
        elif clock["word"]:
            hours, minute = [12 if clock["word"].lower() == "noon" else 0], 0
        else:
            digits = clock["h"] or clock["h2"] or clock["h3"]
            hour, minute = int(clock["h"] or clock["h2"] or clock["h3"]), int(clock["m"] or 0)
            half = (clock["half"] or clock["half2"] or "").lower()
            if half:
                hours = [hour % 12 + 12 * half.startswith("p")]
            elif 1 <= hour <= 12 and digits[0] != "0" and not word[:1].isdigit():  # "at 7" is whichever 7 comes next
                evening = hour % 12 + 12
                hours = [evening] if word == "tonight" or (word and hour < 7) else [hour % 12, evening]
            else:
                hours = [hour]
        times = [datetime.datetime.combine(date, datetime.time(h, minute)) for h in hours]
    except ValueError:  # 25:00, or 31 February
        return None, text
    due = next((t for t in times if t > now), None)
    if not due and word in _DAYS:
        due = times[0] + datetime.timedelta(7)
    elif not due and (not day or clock and clock["word"] == "midnight"):
        due = times[0] + datetime.timedelta(1)
    return (due, rest) if due else (None, text)


def _load():
    try:
        with open(FILE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []
    except ValueError:
        os.replace(FILE, FILE + ".damaged")  # kept, so that nothing is lost silently
        print(f"[Reminders] {FILE} could not be read. It was moved to {FILE}.damaged.")
        return []


def _save(items):
    with open(FILE + ".new", "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    os.replace(FILE + ".new", FILE)


def _add(text, due):
    with _lock:
        _save(_load() + [{"text": text, "due": due.isoformat(timespec="seconds")}])
    start_reminders()


def _say(due):
    now = datetime.datetime.now()
    days = (due.date() - now.date()).days
    day = "today" if days == 0 else "tomorrow" if days == 1 else due.strftime("on %A, %d %B")
    return f"at {due.strftime('%I:%M %p').lstrip('0')} {day}"


def set_reminder(text, when):
    """Reminds the user aloud at a time given in plain words."""
    due = parse_when(when)[0]
    if not due:
        return f"No reminder was set: I need a time that is still to come, and I didn't understand '{when}'."
    _add(f"a reminder: {text}", due)
    return f"I will remind you {_say(due)}: {text}."


def remind_from_speech(sentence):
    """Basic mode: takes the time and the task out of one sentence."""
    due, rest = parse_when(sentence)
    task = re.sub(r"^\W*(?:.*?\bremind me\b)?\s*(?:to|that|about)?\s*", "", " ".join(rest.split()), flags=re.I)
    if not due:
        return "I need a time for that reminder, such as 'at 7 pm' or 'in 20 minutes'."
    return set_reminder(task or "you asked me to remind you", due.strftime("%Y-%m-%d %H:%M:%S"))


def set_alarm(time_string):
    """Sets an alarm or timer from words such as '10 minutes' or 'tomorrow at 6:30 am'."""
    due = parse_when(time_string)[0]
    if not due:
        return "I couldn't understand the time for the alarm."
    _add("your alarm is ringing", due)
    return f"I have set an alarm {_say(due)}."


def start_pomodoro(minutes=25):
    """Starts a focus timer."""
    try:
        minutes = int(minutes)
    except (ValueError, TypeError):
        minutes = 25
    _add(f"your {minutes}-minute focus session is complete. Time for a short break",
         datetime.datetime.now() + datetime.timedelta(minutes=minutes))
    return f"Focus timer started. I'll alert you in {minutes} minutes."


def _waiting():
    return [(datetime.datetime.fromisoformat(item["due"]), item) for item in sorted(_load(), key=lambda i: i["due"])]


def list_reminders():
    """Every reminder, alarm and timer still to come."""
    with _lock:
        found = [f"{item['text'].removeprefix('a reminder: ')}, {_say(due)}" for due, item in _waiting()]
    return "Coming up: " + "; ".join(found) + "." if found else "You have no reminders or alarms set."


def reminders_today():
    """The part of the briefing about today's reminders; empty when there are none."""
    today = datetime.date.today()
    with _lock:
        found = [f"{item['text'].removeprefix('a reminder: ')} {_say(due)}" for due, item in _waiting() if due.date() == today]
    return "Reminders: " + "; ".join(found) + "." if found else ""


def cancel_reminder(text):
    """Cancels the one reminder that matches; 'all' cancels everything."""
    words = set(re.findall(r"\w+", text.lower())) - {"my", "the", "a", "to", "reminder", "reminders", "alarm", "timer", "cancel", "about"}
    with _lock:
        items = _load()
        if words == {"all"}:
            _save([])
            return f"Cancelled all {len(items)}."
        kind = r"alarm|focus session" if re.search(r"alarm|timer", text.lower()) else ""
        found = [i for due, i in _waiting() if re.search(kind, i["text"])
                 and words <= set(re.findall(r"\w+", f"{i['text']} {_say(due)}".lower()))]
        if len(found) != 1:
            return ("Nothing was cancelled: no reminder matches that." if not found
                    else "Nothing was cancelled: more than one matches. " + list_reminders())
        items.remove(found[0])
        _save(items)
    return f"Cancelled: {found[0]['text'].removeprefix('a reminder: ')}."


def _announce(item):
    import engine
    import hud_server

    for _ in range(60):  # lets Jarvis finish his sentence first, for up to 30 seconds
        if hud_server.jarvis_state.get("status") != "speaking":
            break
        time.sleep(0.5)
    due = datetime.datetime.fromisoformat(item["due"])
    late = datetime.datetime.now() - due > datetime.timedelta(minutes=2)
    engine.announcing = True  # keeps the open microphone from hearing this
    try:
        for _ in range(3):
            winsound.Beep(1000, 300)
            time.sleep(0.2)
        engine.speak(f"Anointed, you missed this {_say(due)}: {item['text'].removeprefix('a reminder: ')}." if late
                     else f"Anointed, {item['text']}.")
    finally:
        engine.announcing = False


def _announce_due():
    now = datetime.datetime.now()
    with _lock:
        due = [item for at, item in _waiting() if at <= now]
    for item in due:
        try:
            _announce(item)
        except Exception as e:
            print(f"[Reminders] Could not say '{item['text']}' aloud: {e}")
        # Removed only afterwards, so closing Jarvis mid-sentence repeats it instead of losing it
        with _lock:
            items = _load()
            if item in items:
                items.remove(item)
                _save(items)


def _watch():
    while True:
        try:
            _announce_due()
        except Exception as e:
            print(f"[Reminders] {e}")
        time.sleep(1)


def start_reminders():
    """Starts the watcher once; also announces anything missed while Jarvis was closed."""
    global _thread
    with _lock:
        if not _thread:
            _thread = threading.Thread(target=_watch, daemon=True)
            _thread.start()
