import datetime
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

import requests

from .tasks import read_todos

def get_time():
    """Returns the current time formatted nicely."""
    return datetime.datetime.now().strftime("%I:%M %p")

def get_date():
    """Returns current date and day of the week."""
    return datetime.datetime.now().strftime("%A, %B %d, %Y")

def get_countdown(target_date_str):
    """Returns days remaining to a specific date."""
    try:
        target = datetime.datetime.strptime(target_date_str, "%Y-%m-%d")
        now = datetime.datetime.now()
        diff = target - now
        if diff.days < 0:
            return "That date has already passed, Anointed."
        return f"There are {diff.days} days remaining until {target_date_str}."
    except:
        return "I couldn't calculate that. Please use YYYY-MM-DD format."

def save_note(text):
    """Saves a voice note to a text file."""
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open("notes.txt", "a", encoding="utf-8") as f:
        f.write(f"[{timestamp}] {text}\n")
    return "I've saved that note for you, Anointed."

def get_news():
    """Top world headlines from the BBC's free feed; no key needed."""
    try:
        response = requests.get("https://feeds.bbci.co.uk/news/world/rss.xml", timeout=8)
        response.raise_for_status()
        headlines = [item.findtext("title", "").strip() for item in ET.fromstring(response.content).iter("item")]
    except (requests.RequestException, ET.ParseError):
        return "I'm having trouble connecting to the news network."
    return "Top headlines from the BBC: " + ". ".join(headlines[:3]) + "."

def search_web(query):
    """Searches the live web through You.com's free tier; no key needed."""
    try:
        for wait in (1.5, 0):  # the free tier briefly refuses searches made close together
            response = requests.get("https://api.you.com/v1/agents/search",
                                    params={"query": query, "count": 4}, timeout=8)
            if response.status_code != 429:
                break
            time.sleep(wait)
        if response.status_code in (402, 429):
            return "The free web search is at its limit. Try again in a little while."
        response.raise_for_status()
        results = response.json().get("results") or {}
    except (requests.RequestException, ValueError):
        return "I couldn't reach the web search service."
    found = []
    for item in (results.get("web") or []) + (results.get("news") or []):
        text = " ".join(item.get("snippets") or []) or item.get("description") or ""
        found.append(f"{item.get('title')} ({item.get('url')}, {item.get('page_age') or 'undated'}): {text[:700]}")
    return "\n\n".join(found[:5]) or "The web search found nothing for that."

def daily_briefing():
    """The date, local weather, headlines and to-dos in one go."""
    with ThreadPoolExecutor() as pool:
        weather, news = pool.submit(get_weather, ""), pool.submit(get_news)
    return f"It is {get_time()} on {get_date()}. {weather.result()} {news.result()} {read_todos()}"

def get_weather(location):
    """Fetches real-time weather; an empty location means wherever this PC is."""
    try:
        url = f"https://wttr.in/{location}?format=3"
        response = requests.get(url, timeout=5)
        if response.status_code == 200:
            return f"The current weather in {location or 'your area'} is {response.text.strip()}."
        return f"I couldn't retrieve the weather for {location or 'your area'}."
    except:
        return f"I encountered an error connecting to the weather service."
