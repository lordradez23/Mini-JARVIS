import difflib
import json
import re
import subprocess
import webbrowser
from functools import lru_cache

from .windows import NICKNAMES

def open_website(url):
    """Opens a website in the default browser."""
    webbrowser.open(url)

@lru_cache(maxsize=1)
def _installed_apps():
    """Every app in the Start menu, as {lower-case name: Windows app ID}."""
    listing = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "[Console]::OutputEncoding = [Text.Encoding]::UTF8; ConvertTo-Json -Compress @(Get-StartApps)"],
        capture_output=True, timeout=20, check=True).stdout
    return {app["Name"].lower(): app["AppID"] for app in json.loads(listing) if "uninstall" not in app["Name"].lower()}

def open_app(app_name):
    """Opens any app in the Start menu, allowing for small mishearings."""
    wanted = app_name.lower().strip()
    wanted = NICKNAMES.get(wanted, wanted)
    if not wanted:
        return "Which app should I open?"
    try:
        apps = _installed_apps()
    except (OSError, ValueError, subprocess.SubprocessError):
        return "I couldn't get the list of apps from Windows."
    whole_words = [name for name in apps if re.search(rf"\b{re.escape(wanted)}\b", name)]
    name = wanted if wanted in apps else min(whole_words, key=len, default=None)
    name = name or next(iter(difflib.get_close_matches(wanted, apps, 1, 0.85)), None)
    if not name:
        return f"I couldn't find an app called {app_name}."
    subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + apps[name]])
    return f"Opening {name.title()}."
