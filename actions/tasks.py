import os
import re
import webbrowser
import subprocess
import psutil
import shutil
import datetime
import pyperclip


# ─────────────────────────────────────────────────────────────────
# WEB
# ─────────────────────────────────────────────────────────────────

def open_youtube(query=""):
    """Opens YouTube, optionally searching for a query."""
    if query:
        url = f"https://www.youtube.com/results?search_query={query.replace(' ', '+')}"
        webbrowser.open(url)
        return f"Opening YouTube and searching for {query}."
    webbrowser.open("https://www.youtube.com")
    return "Opening YouTube, Anointed."

def search_google(query):
    """Searches Google for a query."""
    url = f"https://www.google.com/search?q={query.replace(' ', '+')}"
    webbrowser.open(url)
    return f"Searching Google for: {query}."

def open_url(url):
    """Opens any URL in the default browser."""
    if not url.startswith("http"):
        url = "https://" + url
    webbrowser.open(url)
    return f"Opening {url}."


# ─────────────────────────────────────────────────────────────────
# FILES
# ─────────────────────────────────────────────────────────────────

def _desktop():
    """The Desktop; OneDrive moves it on many PCs."""
    home = os.path.expanduser("~")
    moved = os.path.join(home, "OneDrive", "Desktop")
    return moved if os.path.isdir(moved) else os.path.join(home, "Desktop")

def create_text_file(filename, content=""):
    """Creates a .txt file on the Desktop with optional content."""
    desktop = _desktop()
    if not filename.endswith(".txt"):
        filename += ".txt"
    filepath = os.path.join(desktop, filename)
    try:
        with open(filepath, "x", encoding="utf-8") as f:
            f.write(content)
    except FileExistsError:
        return f"'{filename}' already exists on your Desktop, so I left it unchanged."
    return f"Created file '{filename}' on your Desktop."

_HOME_FOLDERS = ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos")
_WINDOWS_FOLDERS = {"desktop": "shell:Desktop", "documents": "shell:Personal", "downloads": "shell:Downloads",
                    "pictures": "shell:My Pictures", "music": "shell:My Music", "videos": "shell:My Video",
                    "home": os.path.expanduser("~"), "this pc": "shell:MyComputerFolder", "recycle bin": "shell:RecycleBinFolder"}

def _search(name, folders):
    """Folders, or files, inside the user's own folders whose names contain every word, newest first."""
    home = os.path.expanduser("~")
    words = re.findall(r"\w+", name.lower())
    found = set()
    for parent in (home, os.path.join(home, "OneDrive")):
        for top in _HOME_FOLDERS:
            for where, inside, files in os.walk(os.path.join(parent, top)):
                inside[:] = [f for f in inside if not f.startswith(".") and f not in ("node_modules", "venv", "__pycache__")]
                found.update(os.path.join(where, f) for f in (inside if folders else files)
                             if words and all(w in f.lower() for w in words))
    return sorted(filter(os.path.exists, found), key=os.path.getmtime, reverse=True)

def open_folder(path=""):
    """Opens a folder by its name, a drive such as "D drive", or the Desktop."""
    name = re.sub(r"\b(my|the|folder|directory)\b", "", path.lower()).strip() or "desktop"
    drive = re.fullmatch(r"([a-z])(?::\\?| drive)", name)
    target = f"{drive.group(1).upper()}:\\" if drive else _WINDOWS_FOLDERS.get(name)
    if drive and not os.path.exists(target):
        return f"There is no {drive.group(1).upper()} drive."
    if not target:
        found = _search(name, folders=True)
        # The closest name wins: "work" before "homework 2024"
        target = min(found, key=lambda p: len(os.path.basename(p)), default=None)
    if not target:
        return f"I couldn't find a folder called {name}."
    subprocess.Popen(["explorer.exe", target])
    return f"Opening {os.path.basename(target) if os.path.isabs(target) and not drive else name}."

# Only documents and media: a voice command must never start a program or a script
_SAFE_FILES = {".pdf", ".txt", ".md", ".csv", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".rtf",
               ".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".mp3", ".wav", ".m4a",
               ".aac", ".flac", ".mp4", ".mov", ".mkv", ".webm", ".avi", ".zip", ".epub"}

def find_files(name):
    """Looks for files by name in the user's own folders."""
    found = _search(name, folders=False)
    if not found:
        return f"I found no file matching {name} in your Desktop, Documents, Downloads, Pictures, Music or Videos."
    listed = "; ".join(f"{os.path.basename(p)} in {os.path.basename(os.path.dirname(p))}, "
                       f"{datetime.date.fromtimestamp(os.path.getmtime(p)):%d %B %Y}" for p in found[:5])
    return f"I found {len(found)}, newest first: {listed}."

def open_file(name):
    """Opens the newest document, picture, song or video that matches."""
    found = [p for p in _search(name, folders=False) if os.path.splitext(p)[1].lower() in _SAFE_FILES]
    if not found:
        return f"I found no document, picture, song or video matching {name}."
    os.startfile(found[0])
    return f"Opening {os.path.basename(found[0])}."

def read_notes():
    """Reads the JARVIS notes file and returns its contents."""
    notes_file = "notes.txt"
    if os.path.exists(notes_file):
        with open(notes_file, "r", encoding="utf-8") as f:
            content = f.read().strip()
        return content if content else "Your notes file is empty, Anointed."
    return "No notes file found. You haven't saved any notes yet."

def list_desktop_files():
    """Lists files on the Desktop."""
    desktop = _desktop()
    files = os.listdir(desktop)
    if not files:
        return "Your Desktop appears to be empty."
    names = ", ".join(files[:10])
    extra = f" and {len(files) - 10} more" if len(files) > 10 else ""
    return f"I found {len(files)} items on your Desktop: {names}{extra}."


# ─────────────────────────────────────────────────────────────────
# MESSAGING / CLIPBOARD
# ─────────────────────────────────────────────────────────────────

def draft_email(to="", subject="", body=""):
    """Opens the default mail client with a pre-filled email draft."""
    import urllib.parse
    mailto = f"mailto:{to}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(body)}"
    webbrowser.open(mailto)
    return f"Opening your email client with a draft{' to ' + to if to else ''}."

def copy_to_clipboard(text):
    """Copies the given text to the system clipboard."""
    pyperclip.copy(text)
    return f"Copied to clipboard: \"{text[:60]}{'...' if len(text) > 60 else ''}\"."

def get_clipboard(limit=200):
    """Reads and returns the start of the current clipboard content."""
    content = pyperclip.paste()
    if content:
        return f"Your clipboard contains: {content[:limit]}."
    return "Your clipboard is currently empty."


# ─────────────────────────────────────────────────────────────────
# MEDIA
# ─────────────────────────────────────────────────────────────────

def open_spotify():
    """Launches the Spotify desktop application."""
    os.system("start spotify")
    return "Launching Spotify, Anointed."

def media_control(action):
    """Controls media playback using keyboard shortcuts."""
    import pyautogui
    action = action.lower()
    if any(w in action for w in ["play", "pause", "resume"]):
        pyautogui.press("playpause")
        return "Toggling playback."
    elif any(w in action for w in ["next", "skip"]):
        pyautogui.press("nexttrack")
        return "Skipping to the next track."
    elif any(w in action for w in ["previous", "back", "prev"]):
        pyautogui.press("prevtrack")
        return "Going back to the previous track."
    elif "stop" in action:
        pyautogui.press("stop")
        return "Stopping playback."
    return "I didn't recognise that media command."


# ─────────────────────────────────────────────────────────────────
# PRODUCTIVITY
# ─────────────────────────────────────────────────────────────────

def add_todo(item):
    """Appends an item to the to-do list file."""
    todo_file = "jarvis_todo.txt"
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(todo_file, "a", encoding="utf-8") as f:
        f.write(f"[ ] {item}  ({timestamp})\n")
    return f"Added to your to-do list: \"{item}\"."

def _todos():
    """Lines of the to-do list; finished ones start with [x]."""
    if not os.path.exists("jarvis_todo.txt"):
        return []
    with open("jarvis_todo.txt", "r", encoding="utf-8") as f:
        return [line for line in f.read().splitlines() if line.strip()]

def _open_todos():
    """What is still to be done, without the box and the time it was added."""
    return [re.sub(r"^\[ \] |\s+\([\d: -]+\)$", "", line) for line in _todos() if not line.startswith("[x]")]

def read_todos():
    """Reads and speaks the to-do list."""
    items = _open_todos()
    if not items:
        return "Your to-do list is empty."
    more = f". And {len(items) - 10} more" if len(items) > 10 else ""
    return f"You have {len(items)} on your to-do list: " + ". ".join(items[:10]) + more + "."

def complete_todo(item):
    """Ticks off the one to-do that matches."""
    words = set(re.findall(r"\w+", item.lower()))
    lines = _todos()
    found = [i for i, line in enumerate(lines)
             if words and not line.startswith("[x]") and words <= set(re.findall(r"\w+", line.lower()))]
    if len(found) != 1:
        return f"Nothing was ticked off: {'more than one item matches' if found else 'no item matches'} that."
    lines[found[0]] = "[x]" + lines[found[0]].removeprefix("[ ]")
    with open("jarvis_todo.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return f"Done. That leaves {len(_open_todos())}."

def clear_todos():
    """Clears the entire to-do list."""
    todo_file = "jarvis_todo.txt"
    if os.path.exists(todo_file):
        open(todo_file, "w").close()
        return "Your to-do list has been cleared."
    return "There's nothing on your to-do list to clear."


# ─────────────────────────────────────────────────────────────────
# SYSTEM INFO
# ─────────────────────────────────────────────────────────────────

def check_disk_space():
    """Reports disk usage for each drive."""
    results = []
    for part in psutil.disk_partitions():
        try:
            usage = psutil.disk_usage(part.mountpoint)
            free_gb  = usage.free  / (1024 ** 3)
            total_gb = usage.total / (1024 ** 3)
            pct_used = usage.percent
            results.append(
                f"Drive {part.device}: {free_gb:.1f} GB free of {total_gb:.1f} GB ({pct_used}% used)"
            )
        except PermissionError:
            continue
    return ". ".join(results) if results else "Could not retrieve disk information."

def list_running_processes(top_n=8):
    """Lists the top N processes by CPU usage."""
    procs = []
    for p in psutil.process_iter(['name', 'cpu_percent', 'memory_percent']):
        try:
            procs.append(p.info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    # Sort by cpu_percent
    procs = sorted(procs, key=lambda x: x.get('cpu_percent', 0), reverse=True)[:top_n]
    names = [p['name'] for p in procs if p.get('name')]
    return f"Top running processes by CPU: {', '.join(names)}."

def get_network_status():
    """Returns basic network stats."""
    net = psutil.net_io_counters()
    sent_mb = net.bytes_sent / (1024 ** 2)
    recv_mb = net.bytes_recv / (1024 ** 2)
    return f"Network: {sent_mb:.1f} MB sent, {recv_mb:.1f} MB received this session."
