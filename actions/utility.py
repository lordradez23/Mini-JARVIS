import datetime
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

import requests

from .reminders import reminders_today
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

def get_news(topic=""):
    """Headlines: the BBC's world news, or Google News for a topic. Neither needs a key."""
    try:
        if topic:
            response = requests.get("https://news.google.com/rss/search", params={"q": topic, "hl": "en"}, timeout=8)
        else:
            response = requests.get("https://feeds.bbci.co.uk/news/world/rss.xml", timeout=8)
        response.raise_for_status()
        headlines = [item.findtext("title", "").strip() for item in ET.fromstring(response.content).iter("item")]
    except (requests.RequestException, ET.ParseError):
        return "I'm having trouble connecting to the news network."
    if not headlines:
        return f"I found no news about {topic or 'the world'}."
    return f"Top headlines {'about ' + topic if topic else 'from the BBC'}: " + ". ".join(headlines[:3]) + "."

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
    """The date, local weather, headlines, reminders and to-dos in one go."""
    with ThreadPoolExecutor() as pool:
        weather, news = pool.submit(get_weather, ""), pool.submit(get_news)
    return f"It is {get_time()} on {get_date()}. {weather.result()} {news.result()} {reminders_today()} {read_todos()}"

# Open-Meteo's weather codes, by the lowest code of each kind
_SKY = [(0, "clear"), (2, "partly cloudy"), (3, "cloudy"), (45, "foggy"), (51, "drizzle"), (61, "rain"),
        (71, "snow"), (80, "showers"), (85, "snow showers"), (95, "thunderstorms")]

def _sky(code):
    return [name for lowest, name in _SKY if code >= lowest][-1]

def get_weather(location):
    """Weather now and for the next two days; an empty location means wherever this PC is."""
    try:
        if location:
            places = requests.get("https://geocoding-api.open-meteo.com/v1/search", timeout=8,
                                  params={"name": location.split(",")[0].strip(), "count": 1}).json().get("results")
            if not places:
                return f"I couldn't find a place called {location}."
            place, name = places[0], f"{places[0]['name']}, {places[0].get('country', '')}".strip(", ")
        else:
            place = requests.get("https://ipwho.is/", timeout=8).json()
            name = place["city"]
        data = requests.get("https://api.open-meteo.com/v1/forecast", timeout=8, params={
            "latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto", "forecast_days": 3,
            "current": "temperature_2m,weather_code",
            "daily": "weather_code,temperature_2m_min,temperature_2m_max,precipitation_probability_max"}).json()
        now, daily = data["current"], data["daily"]
        days = []
        for i, date in enumerate(daily["time"]):
            day = ["Today", "Tomorrow"][i] if i < 2 else f"{datetime.date.fromisoformat(date):%A}"
            days.append(f"{day}: {_sky(daily['weather_code'][i])}, {daily['temperature_2m_min'][i]:.0f} to "
                        f"{daily['temperature_2m_max'][i]:.0f} degrees, {daily['precipitation_probability_max'][i]} percent chance of rain.")
        return f"In {name} it is {now['temperature_2m']:.0f} degrees and {_sky(now['weather_code'])}. " + " ".join(days)
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return "I couldn't reach the weather service."
