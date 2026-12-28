"""Closes apps and single browser tabs the way a click on their X does, so unsaved work is not lost."""
import ctypes
import re
import time
from ctypes import wintypes

import psutil

BROWSERS = {"chrome", "msedge", "firefox", "brave", "opera", "vivaldi"}
_BROWSER_TITLES = {"chrome", "edge", "firefox", "brave", "opera", "vivaldi"}
# What people call an app, and the name Windows shows
NICKNAMES = {"browser": "microsoft edge", "edge": "microsoft edge", "msedge": "microsoft edge", "chrome": "google chrome",
             "vs code": "visual studio code", "file explorer": "explorer"}
_DESKTOP = {"Progman", "WorkerW", "Shell_TrayWnd"}  # closing these would offer to shut Windows down
_WM_CLOSE = 0x10


def _words(text):
    return set(re.findall(r"\w+", text.lower()))


def _open_windows():
    """(handle, program, the app's name from the title) of every visible window, front to back."""
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def add(handle, _):
        text, kind, process = ctypes.create_unicode_buffer(512), ctypes.create_unicode_buffer(99), wintypes.DWORD()
        user32.GetWindowTextW(handle, text, 512)
        user32.GetClassNameW(handle, kind, 99)
        if user32.IsWindowVisible(handle) and text.value and kind.value not in _DESKTOP:
            user32.GetWindowThreadProcessId(handle, ctypes.byref(process))
            try:
                program = psutil.Process(process.value).name().lower().removesuffix(".exe")
            except psutil.Error:
                program = ""
            # "Budget - Word" and "Feed | LinkedIn" name the app last
            parts = re.split(r" [-–—|] ", text.value)
            if program in BROWSERS:  # some add the profile's name after their own
                parts = [part for part in parts if _words(part) & _BROWSER_TITLES] or parts
            found.append((handle, program, parts[-1]))
        return True

    user32.EnumWindows(add, 0)
    return found


def _is_app(wanted, program, title):
    joined = re.sub(r"\W", "", wanted)
    if program in BROWSERS:
        program = ""  # it runs web apps too, so only the title tells them apart
    return bool(joined) and (joined in (program, re.sub(r"\W", "", title.lower())) or _words(wanted) <= _words(title))


def _is_browser(program, title):
    # An installed web app, such as LinkedIn, runs in the browser's program under its own title
    return program in BROWSERS and bool(_words(title) & _BROWSER_TITLES)


def close_app(app_name):
    """Closes every window of an app. A name that is only a browser tab closes just that tab."""
    wanted = app_name.lower().strip()
    wanted = NICKNAMES.get(wanted, wanted).removeprefix("microsoft ")  # Word calls itself just "Word"
    windows = [w[0] for w in _open_windows() if _is_app(wanted, *w[1:])]
    if not windows:
        if _words(wanted) and any(_words(wanted) <= _words(tab[0]) for tab in _tabs()):
            return close_tab(app_name)
        return f"Nothing was closed: I see no open window for {app_name}."
    user32 = ctypes.windll.user32
    refused = [h for h in windows if not user32.PostMessageW(wintypes.HWND(h), _WM_CLOSE, 0, 0)]
    if refused:
        return f"Windows won't let me close {app_name}. It may be running as administrator."
    for _ in range(25):
        if not any(user32.IsWindowVisible(wintypes.HWND(h)) for h in windows):
            return f"Closed {app_name}."
        time.sleep(0.2)
    return f"I asked {app_name} to close, but it is still open. It may be asking about unsaved work."


def _tabs():
    """(name, selected, close button) of every browser tab, frontmost window first."""
    import comtypes
    import comtypes.client

    comtypes.CoInitialize()  # each voice command runs on its own thread
    uia = comtypes.client.GetModule("UIAutomationCore.dll")
    automation = comtypes.client.CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
    everything = automation.CreateTrueCondition()
    tabs = []

    def children(element):
        found = element.FindAll(uia.TreeScope_Children, everything)
        return [found.GetElement(i) for i in range(found.Length)]

    def look(element):
        for child in children(element):
            if child.CurrentControlType == uia.UIA_TabItemControlTypeId:
                button = next((b for b in children(child) if b.CurrentControlType == uia.UIA_ButtonControlTypeId), None)
                pattern = child.GetCurrentPattern(uia.UIA_SelectionItemPatternId)
                selected = pattern and pattern.QueryInterface(uia.IUIAutomationSelectionItemPattern).CurrentIsSelected
                press = button and button.GetCurrentPattern(uia.UIA_InvokePatternId)
                tabs.append((child.CurrentName or "", bool(selected),
                             press and press.QueryInterface(uia.IUIAutomationInvokePattern)))
            elif child.CurrentControlType != uia.UIA_DocumentControlTypeId:  # a web page can have tabs of its own
                look(child)

    for handle, program, title in _open_windows():
        if _is_browser(program, title):
            try:
                look(automation.ElementFromHandle(handle))
            except comtypes.COMError:
                pass  # the window went away meanwhile
    return tabs


def close_tab(name=""):
    """Closes one browser tab: the one in front, or the one whose title has these words."""
    wanted = _words(name) - {"tab", "the", "this", "current", "my"}
    tabs = _tabs()
    if not tabs:
        return "I can't see any open browser tabs."
    found = [t for t in tabs if wanted <= _words(t[0])]
    if not found and wanted <= _BROWSER_TITLES | {"google", "microsoft", "browser"}:
        wanted, found = set(), tabs  # "this tab on Google" names the browser, not the page
    if not found:
        return f"Nothing was closed: no open tab matches {name}."
    current = [t for t in found if t[1]]
    if wanted and len(found) > 1 and len(current) != 1:
        return f"Nothing was closed: {len(found)} tabs match {name}. Which one?"
    title, _, close = (current or found)[0]
    if not close:
        return "Nothing was closed: this browser doesn't let me close a single tab."
    close.Invoke()
    title = title.split(" - Memory usage")[0]
    for _ in range(10):
        time.sleep(0.2)
        if len(_tabs()) < len(tabs):
            return f"Closed the tab {title}."
    return f"I asked the tab {title} to close, but it is still open. The page may be asking you to confirm."
