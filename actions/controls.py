"""Works inside apps: reads, clicks and types into the controls of the window in front.

Anything that could send, buy, pay for or delete something returns NeedsYes instead of acting.
The caller asks the user, and passes the same key back once they have said yes.
"""
import ctypes
import re
import time
from collections import namedtuple
from ctypes import wintypes

from .windows import NICKNAMES, _DESKTOP, _is_app, _open_windows, _words

NeedsYes = namedtuple("NeedsYes", "key question")
Control = namedtuple("Control", "name kind element")

# shortcut: English labels only. The model's own "risky" flag covers other languages and unnamed icons
_RISKY = re.compile(
    r"\b(send|post|publish|share|reply|submit|tweet|comment|forward|buy|pay|order|purchase|check ?out|subscribe|donate|"
    r"transfer|withdraw|deposit|book|reserve|bid|trade|sell|delete|remove|discard|erase|clear|empty|trash|bin|uninstall|"
    r"format|reset|restore|unsubscribe|leave|block|unfriend|deactivate|close account|permanently|confirm|yes|ok|okay|"
    r"accept|agree|allow|approve|authori[sz]e|grant|install|run|sign|log ?out|don'?t save|replace|overwrite|call|dial|"
    r"continue|proceed|finish|done|apply|move to)\b", re.I)
_KINDS = {50000: "button", 50002: "checkbox", 50003: "drop-down", 50004: "text box", 50005: "link", 50007: "item",
          50011: "menu", 50013: "option", 50019: "tab", 50024: "item", 50029: "item", 50030: "text box", 50031: "button"}
_TEXT_BOXES = {50004, 50030}
_KEYS = {"enter": "enter", "tab": "tab", "escape": "esc", "space": "space", "backspace": "backspace", "delete": "delete",
         "up": "up", "down": "down", "left": "left", "right": "right", "page up": "pageup", "page down": "pagedown",
         "home": "home", "end": "end", "select all": "ctrl+a", "copy": "ctrl+c", "paste": "ctrl+v", "undo": "ctrl+z",
         "redo": "ctrl+y", "save": "ctrl+s", "find": "ctrl+f"}


def _automation():
    import comtypes
    import comtypes.client

    comtypes.CoInitialize()  # each voice command runs on its own thread
    uia = comtypes.client.GetModule("UIAutomationCore.dll")
    automation = comtypes.client.CreateObject(uia.CUIAutomation8, interface=uia.IUIAutomation2)
    automation.TransactionTimeout = 5000  # an app that opens a dialog may not answer until it is closed
    return uia, automation


def _title(handle):
    text = ctypes.create_unicode_buffer(512)
    ctypes.windll.user32.GetWindowTextW(wintypes.HWND(handle), text, 512)
    return text.value


def _window(app):
    """The window to work in: the one in front, or the named app's. None if there is none.

    Windows may refuse to bring it to the front. Clicks work anyway; typing and keys check first."""
    user32 = ctypes.windll.user32
    if app.strip():
        wanted = app.lower().strip()
        wanted = NICKNAMES.get(wanted, wanted).removeprefix("microsoft ")
        handle = next((w[0] for w in _open_windows() if _is_app(wanted, *w[1:])), None)
        if not handle:
            return None
        if user32.IsIconic(wintypes.HWND(handle)):
            user32.ShowWindow(wintypes.HWND(handle), 9)
        # Windows lets a program change the front window only after a key press, so this taps Alt
        user32.keybd_event(0x12, 0, 0, 0)
        user32.SetForegroundWindow(wintypes.HWND(handle))
        user32.keybd_event(0x12, 0, 2, 0)
        for _ in range(10):
            if user32.GetForegroundWindow() == handle:
                break
            time.sleep(0.1)
        return handle
    handle = user32.GetForegroundWindow()
    kind = ctypes.create_unicode_buffer(99)
    user32.GetClassNameW(wintypes.HWND(handle), kind, 99)
    return handle if handle and kind.value not in _DESKTOP else None


def _controls(uia, automation, handle):
    """The usable controls of a window and of any menu it has open."""
    window = automation.ElementFromHandle(handle)
    places, root = [window], automation.GetRootElement()
    same_app = root.FindAll(uia.TreeScope_Children, automation.CreatePropertyCondition(
        uia.UIA_ProcessIdPropertyId, window.CurrentProcessId))
    for i in range(same_app.Length):
        other = same_app.GetElement(i)
        if not other.CurrentName or other.CurrentClassName == "#32768":  # an open menu, not a second window
            if other.CurrentNativeWindowHandle != handle:
                places.insert(0, other)

    cache = automation.CreateCacheRequest()
    for prop in (uia.UIA_NamePropertyId, uia.UIA_ControlTypePropertyId, uia.UIA_IsPasswordPropertyId):
        cache.AddProperty(prop)
    usable = automation.CreateAndCondition(
        automation.CreatePropertyCondition(uia.UIA_IsEnabledPropertyId, True),
        automation.CreatePropertyCondition(uia.UIA_IsOffscreenPropertyId, False))
    result = []
    for place in places:
        found = place.FindAllBuildCache(uia.TreeScope_Descendants, usable, cache)
        for i in range(found.Length):
            element = found.GetElement(i)
            kind = _KINDS.get(element.CachedControlType)
            if kind:
                result.append(Control((element.CachedName or "").strip(), kind, element))
    return result


def _open(app):
    """(uia, automation, window handle, controls), or a sentence saying why not."""
    handle = _window(app)
    if not handle:
        return f"{app} doesn't have a window open." if app.strip() else "There is no app window in front."
    uia, automation = _automation()
    controls = _controls(uia, automation, handle)
    if len(controls) < 15:  # browsers describe a page only after they are first asked
        time.sleep(1)
        controls = _controls(uia, automation, handle)
    return uia, automation, handle, controls


def read_controls(app=""):
    """Names what can be clicked or typed into."""
    opened = _open(app)
    if isinstance(opened, str):
        return opened
    names = list(dict.fromkeys(f"{c.name[:60]} ({c.kind})" for c in opened[3] if c.name))
    more = f"; and {len(names) - 80} more" if len(names) > 80 else ""
    return f"In '{_title(opened[2])}': " + ("; ".join(names[:80]) + more if names else "I can't see any named controls.")


def _match(name, controls):
    """The controls that fit a name best: exact, then all words, ignoring words such as 'button'."""
    plain = re.sub(r"\b(the|button|link|menu|box|field|checkbox|option|icon)\b", "", name.lower()).strip() or name.lower().strip()
    exact = [c for c in controls if c.name.lower() in (name.lower().strip(), plain)]
    words = _words(plain)
    return exact or [c for c in controls if words and words <= _words(c.name)]


def _pick(name, controls):
    """One control, or a sentence saying why not."""
    found = _match(name, controls)
    if not found:
        return f"I can't see anything called {name} there. Use read_controls to see what there is."
    names = list(dict.fromkeys(c.name for c in found))
    if len(names) > 1:
        return f"Nothing was done: {name} could be any of these: " + "; ".join(names[:6]) + "."
    # A label often repeats on what is inside or around it; two separate buttons are a real choice
    kinds = [c for c in found if c.kind == found[0].kind]
    if len(kinds) > 1:
        return f"Nothing was done: there are {len(kinds)} called {names[0]}, and I can't tell which one you mean."
    return found[0]


def click_control(name, app="", risky=False, confirmed=None):
    """Clicks one button, link, menu, tab or checkbox."""
    import comtypes

    opened = _open(app)
    if isinstance(opened, str):
        return opened
    uia, _, handle, controls = opened
    target = _pick(name, controls)
    if isinstance(target, str):
        return target
    title = _title(handle)
    key = ("click", target.name, handle)
    if (risky or _RISKY.search(target.name.replace("\u2019", "'"))) and confirmed != key:
        return NeedsYes(key, f"Shall I click {target.name} in {title}?")

    def pattern(number, interface):
        found = target.element.GetCurrentPattern(number)
        return found and found.QueryInterface(interface)

    try:
        invoke = pattern(uia.UIA_InvokePatternId, uia.IUIAutomationInvokePattern)
        toggle = pattern(uia.UIA_TogglePatternId, uia.IUIAutomationTogglePattern)
        select = pattern(uia.UIA_SelectionItemPatternId, uia.IUIAutomationSelectionItemPattern)
        expand = pattern(uia.UIA_ExpandCollapsePatternId, uia.IUIAutomationExpandCollapsePattern)
        if invoke:
            invoke.Invoke()
        elif toggle:
            toggle.Toggle()
        elif select:
            select.Select()
        elif expand:
            expand.Expand()
        else:
            target.element.SetFocus()
    except comtypes.COMError as error:
        # The click went through, but the app is busy, for example with a dialog it has opened
        if error.hresult & 0xFFFFFFFF not in (0x80131505, 0x80040201):
            return f"{target.name} didn't respond to a click."
    time.sleep(0.4)
    return f"Clicked {target.name}. The window in front is now '{_title(ctypes.windll.user32.GetForegroundWindow())}'."


def _type(text):
    """Types any characters, whatever the keyboard layout. False if Windows refuses, as it does for apps run as administrator."""
    class Key(ctypes.Structure):
        _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

    class Input(ctypes.Structure):
        # The padding makes room for the larger mouse version of this structure
        _fields_ = [("type", wintypes.DWORD), ("key", Key), ("padding", ctypes.c_byte * 8)]

    units = text.encode("utf-16-le")
    for i in range(0, len(units), 2):
        code = int.from_bytes(units[i:i + 2], "little")
        pair = (Input * 2)(Input(1, Key(0, code, 4)), Input(1, Key(0, code, 4 | 2)))
        if ctypes.windll.user32.SendInput(2, pair, ctypes.sizeof(Input)) != 2:
            return False
        time.sleep(0.005)
    return True


def type_text(text, field="", app=""):
    """Types into a text box. It never presses Enter, so nothing is sent."""
    opened = _open(app)
    if isinstance(opened, str):
        return opened
    uia, automation, handle, controls = opened
    if field.strip():
        target = _pick(field, [c for c in controls if c.kind in ("text box", "drop-down")])
        if isinstance(target, str):
            return target
        target.element.SetFocus()
        time.sleep(0.2)
    focused = automation.GetFocusedElement()
    if focused.CurrentControlType not in _TEXT_BOXES and not field.strip():
        boxes = [c for c in controls if c.kind == "text box"]
        if len(boxes) != 1:
            return "Nothing was typed: no text box is selected. Say which one, or click into it."
        boxes[0].element.SetFocus()
        time.sleep(0.2)
        focused = automation.GetFocusedElement()
    if focused.CurrentIsPassword:
        return "Nothing was typed: that is a password box, so please type it yourself."
    if ctypes.windll.user32.GetForegroundWindow() != handle:
        return "Nothing was typed: that window isn't in front. Ask the user to click on it, then try again."
    text = " ".join(text.split())  # a line break would send the message in many chat apps
    if not _type(text):
        return "Windows didn't let me type all of that there."
    return f"Typed it into {focused.CurrentName or _title(handle)}. It has not been sent."


def press_key(key, app="", risky=False, confirmed=None):
    """Presses one key or a common shortcut."""
    import pyautogui

    keys = _KEYS.get(key.lower().strip())
    if not keys:
        return f"I can't press {key}."
    handle = _window(app)
    if not handle:
        return f"{app} doesn't have a window open." if app.strip() else "There is no app window in front."
    _, automation = _automation()
    focused = automation.GetFocusedElement()
    name, editing = focused.CurrentName or "", focused.CurrentControlType in _TEXT_BOXES
    if keys == "enter":
        safe = editing and re.search(r"search|address|find", name, re.I)
    else:
        safe = editing or keys not in ("space", "delete", "backspace")
    wanted = ("press", keys, handle)
    if (risky or not safe) and confirmed != wanted:
        return NeedsYes(wanted, f"Shall I press {key} in {_title(handle)}?")
    if ctypes.windll.user32.GetForegroundWindow() != handle:
        return "Nothing was pressed: that window isn't in front. Ask the user to click on it, then try again."
    pyautogui.hotkey(*keys.split("+"))
    return f"Pressed {key}."
