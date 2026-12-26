import os
import re
import subprocess
import webbrowser

def open_website(url):
    """Opens a website in the default browser."""
    webbrowser.open(url)

def open_app(app_name):
    """Opens a system application."""
    apps = {
        "notepad": "start notepad",
        "calculator": "start calc",
        "browser": "start msedge",
        "spotify": "start spotify"
    }
    app_cmd = apps.get(app_name.lower())
    if app_cmd:
        os.system(app_cmd)
        return f"Opening {app_name} for you, Anointed."
    return f"I don't have a shortcut for {app_name} yet."

def close_app(app_name):
    """Closes a system application."""
    # taskkill treats * as a wildcard, so only plain names may reach it
    if not re.fullmatch(r"[\w .+-]+", app_name):
        return "That doesn't look like a valid application name."
    result = subprocess.run(["taskkill", "/F", "/IM", f"{app_name}.exe"], capture_output=True)
    if result.returncode:
        return f"Nothing was closed: Windows could not close a program called {app_name}.exe."
    return f"Closed {app_name}."
