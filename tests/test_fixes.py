"""Run with: python -m unittest discover tests   (no mic, API key or packages needed)"""
import asyncio
import datetime
import inspect
import os
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

for name in ["pyautogui", "winsound", "wikipedia", "pyperclip", "google", "google.genai",
             "dotenv", "pyttsx3", "flask", "psutil", "requests", "speech_recognition", "pyaudio"]:
    sys.modules[name] = MagicMock()
sr = sys.modules["speech_recognition"]
for name in ["WaitTimeoutError", "UnknownValueError", "RequestError"]:
    setattr(sr, name, type(name, (Exception,), {}))
os.environ.pop("GEMINI_API_KEY", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import actions
import brain
import conversation
import engine
import main
import memory_client
from actions import apps, controls, reminders, windows
from safety import redact

actions.start_reminders = reminders.start_reminders = MagicMock()  # nothing is read out during tests


class PowerConfirmation(unittest.TestCase):
    def run_commands(self, *heard):
        with patch.object(main.hud_server, "start_hud"), patch.object(engine, "speak"), \
             patch.object(engine, "listen", side_effect=[*heard, "goodbye"]), \
             patch.object(actions, "system_state") as power:
            main.main()
        return [c.args[0] for c in power.call_args_list]

    def test_only_yes_goes_ahead(self):
        self.assertEqual(self.run_commands("how do i restart my router", "no"), [])
        self.assertEqual(self.run_commands("restart", "none"), [])
        self.assertEqual(self.run_commands("shutdown", "yesterday"), [])
        self.assertEqual(self.run_commands("restart", "yes please"), ["restart"])
        self.assertEqual(self.run_commands("shutdown", "yes"), ["shutdown"])
        self.assertEqual(self.run_commands("shut down the pc", "yes"), ["shutdown"])
        self.assertEqual(self.run_commands("reboot", "yes"), ["restart"])

    def test_stop_inside_a_command_does_not_quit(self):
        with patch.object(actions, "media_control") as media, patch.object(actions, "add_todo") as todo:
            self.run_commands("stop music", "remind me to stop by the bank")
        media.assert_called_once()
        todo.assert_called_once_with("stop by the bank")


class Keywords(unittest.TestCase):
    def test_intents(self):
        for query, intent, parameter in [
            ("write a program in python", None, None),
            ("that is quite nice", None, None),
            ("how is my commute", None, None),
            ("how much ram is free", "HARDWARE", None),
            ("mute", "VOLUME", None),
            ("stop", "SHUT_UP", None),
            ("open instagram.com", "WEB_OPEN", "instagram.com"),
            ("play lofi beats on youtube", "WEB_YOUTUBE", "lofi beats"),
            ("open youtube", "WEB_YOUTUBE", ""),
            ("set an alarm for 10 minutes", "ALARM", "set an alarm for 10 minutes"),
            ("start a focus timer for 20 minutes", "PRODUCTIVITY_POMODORO", "20"),
            ("add to my to-do list buy milk", "PRODUCTIVITY_TODO_ADD", "buy milk"),
            ("remind me to buy milk", "PRODUCTIVITY_TODO_ADD", "buy milk"),
            ("remind me to restart the router at 7", "REMINDER", "remind me to restart the router at 7"),
            ("cancel the alarm", "REMINDER_CANCEL", "the alarm"),
            ("what are my reminders", "REMINDER_LIST", None),
            ("set the volume to 40", "VOLUME", None),
            ("what's on my screen", "SCREEN_LOOK", "what's on my screen"),
            ("lock my pc", "LOCK", None),
            ("jarvis, click the send button", "UI_CLICK", "send button"),
            ("press enter", "UI_PRESS", "enter"),
            ("close this tab on google", "TAB_CLOSE", ""),
            ("jarvis, close the youtube tab", "TAB_CLOSE", "youtube"),
            ("close the linkedin app", "APP_CLOSE", "linkedin"),
            ("open my school folder", "FILE_OPEN_FOLDER", "school folder"),
            ("find the file called budget", "FILE_FIND", "budget"),
            ("mark buy milk as done", "PRODUCTIVITY_TODO_DONE", "buy milk"),
        ]:
            with self.subTest(query):
                found = brain._local_classify(query) or {}
                self.assertEqual((found.get("intent"), found.get("parameter")), (intent, parameter))


class Actions(unittest.TestCase):
    def test_kg_to_lbs(self):
        self.assertIn("11.02 lbs", actions.convert_units("convert 5 kg to lbs"))

    def test_create_file_never_overwrites(self):
        with tempfile.TemporaryDirectory() as home, \
             patch.object(os.path, "expanduser", return_value=home):
            os.mkdir(os.path.join(home, "Desktop"))
            self.assertIn("Created", actions.create_text_file("notes", "keep"))
            self.assertIn("already exists", actions.create_text_file("notes"))
            with open(os.path.join(home, "Desktop", "notes.txt")) as f:
                self.assertEqual(f.read(), "keep")
            os.makedirs(os.path.join(home, "OneDrive", "Desktop"))
            actions.create_text_file("moved")
            self.assertIn("moved.txt", actions.list_desktop_files())

    def test_picks_the_right_control(self):
        def control(name, kind="button"):
            return controls.Control(name, kind, None)
        shown = [control("Send"), control("Send feedback"), control("File", "menu"), control("Reply"), control("Reply"),
                 control("Notes", "item"), control("Notes", "text box")]
        self.assertEqual(controls._pick("the send button", shown).name, "Send")
        self.assertEqual(controls._pick("file menu", shown).name, "File")
        self.assertEqual(controls._pick("feedback", shown).name, "Send feedback")
        self.assertEqual(controls._pick("notes", shown).kind, "item")
        self.assertIn("2 called Reply", controls._pick("reply", shown))
        self.assertIn("can't see", controls._pick("print", shown))
        self.assertIn("could be any", controls._pick("sen d", [control("d sen one"), control("d sen two")]))

    def test_risky_labels(self):
        for label in ["Send", "Place order", "Pay now", "Delete chat", "Move to Recycle Bin", "OK", "Yes", "Don\u2019t save",
                      "Don't save", "Post", "Sign out", "Allow", "Checkout", "Buy it now"]:
            self.assertTrue(controls._RISKY.search(label.replace("\u2019", "'")), label)
        for label in ["File", "Search", "Settings", "Bold", "Back", "Next", "Play", "Inbox"]:
            self.assertFalse(controls._RISKY.search(label), label)

    def test_basic_mode_asks_before_a_risky_click(self):
        for reply, expected in [("yes", 1), ("no", 0)]:
            clicked = []

            def click(name, confirmed=None):
                if not confirmed:
                    return actions.NeedsYes("key", "Shall I click Send?")
                clicked.append(name)
                return "Clicked"
            with patch.object(engine, "speak"), patch.object(engine, "listen", return_value=reply):
                main.act_in_app(click, "send")
            self.assertEqual(len(clicked), expected)

    def test_closes_the_named_app_only(self):
        shown = [(1, "claude", "Claude"), (2, "msedge", "LinkedIn"), (3, "msedge", "Microsoft\u200b Edge"),
                 (4, "chrome", "Google Chrome"), (5, "winword", "Word"), (6, "notepad", "Notepad")]
        for name, handles in [("Claude", [1]), ("LinkedIn", [2]), ("Edge", [3]), ("browser", [3]), ("chrome", [4]),
                              ("Microsoft Word", [5]), ("excel", []), ("word", [5]), ("note pad", [6]), ("*", []), ("", []), ("x & calc", [])]:
            with self.subTest(name), patch.object(windows, "_open_windows", return_value=shown), \
                 patch.object(windows, "_tabs", return_value=[]), patch.object(windows, "ctypes") as win:
                win.windll.user32.IsWindowVisible.return_value = 0
                said = actions.close_app(name)
                sent = win.windll.user32.PostMessageW.call_args_list
                self.assertEqual(len(sent), len(handles))
                self.assertEqual([c.args[0].value for c in sent], handles)
                self.assertIn("Closed" if handles else "Nothing was closed", said)

    def test_closes_one_tab_not_the_browser(self):
        def tab(title, front=False):
            return title, front, MagicMock()
        for name, closed in [("", 1), ("this tab", 1), ("youtube", 0), ("bank", None), ("docs", None), ("news", 1), ("Google", 1)]:
            tabs = [tab("YouTube"), tab("BBC News", True), tab("Docs one"), tab("Docs two"), tab("News")]
            with self.subTest(name), patch.object(windows, "_tabs", side_effect=[tabs, tabs[1:]]), patch.object(time, "sleep"):
                said = actions.close_tab(name)
            self.assertEqual([i for i, t in enumerate(tabs) if t[2].Invoke.called], [] if closed is None else [closed])
            self.assertIn("Nothing was closed" if closed is None else "Closed the tab", said)
        with patch.object(windows, "_open_windows", return_value=[(1, "chrome", "Google Chrome")]), \
             patch.object(windows, "_tabs", return_value=[tab("LinkedIn"), tab("Mail", True)]), \
             patch.object(windows, "close_tab") as one:
            actions.close_app("LinkedIn")  # only open as a tab
            one.assert_called_once_with("LinkedIn")

    def test_opens_any_folder(self):
        with tempfile.TemporaryDirectory() as home, patch.object(os.path, "expanduser", return_value=home), \
             patch("subprocess.Popen") as start:
            for name in ["Homework 2024", "Work"]:
                os.makedirs(os.path.join(home, "Documents", name))
            for name, target in [("my downloads folder", "shell:Downloads"), ("", "shell:Desktop"),
                                 ("work", os.path.join(home, "Documents", "Work")),
                                 ("homework", os.path.join(home, "Documents", "Homework 2024"))]:
                actions.open_folder(name)
                self.assertEqual(start.call_args.args[0], ["explorer.exe", target])
            start.reset_mock()
            self.assertIn("couldn't find", actions.open_folder("taxes"))
            start.assert_not_called()

    def test_news_search_and_briefing(self):
        class Offline(Exception):
            pass
        requests = sys.modules["requests"]
        feed = b"<rss><channel><title>BBC</title>" + b"".join(b"<item><title>Story %d</title></item>" % n for n in range(5)) + b"</channel></rss>"
        with patch.object(requests, "RequestException", Offline), patch.object(requests, "get") as get:
            get.return_value = MagicMock(status_code=200, content=feed, text="")
            self.assertEqual(actions.get_news(), "Top headlines from the BBC: Story 0. Story 1. Story 2.")
            self.assertIn("about chess", actions.get_news("chess"))
            self.assertEqual(get.call_args.kwargs["params"]["q"], "chess")
            with patch.object(actions.utility, "get_weather", return_value="Lagos is warm."):
                briefing = actions.daily_briefing()
            self.assertIn("Lagos is warm.", briefing)
            self.assertIn("Story 0", briefing)

            get.return_value.json.return_value = {"results": {"web": [
                {"title": "Final", "url": "https://x.test", "snippets": ["Spain won " + "x" * 5000]}, {"title": "Bare", "url": "u"}]}}
            found = actions.search_web("who won & why")
            self.assertIn("Spain won", found)
            self.assertLess(len(found), 1000)
            self.assertEqual(get.call_args.kwargs["params"]["query"], "who won & why")
            get.return_value.json.return_value = {}
            self.assertIn("found nothing", actions.search_web("x"))
            get.return_value.status_code = 429
            with patch.object(time, "sleep"):
                self.assertIn("limit", actions.search_web("x"))

            get.side_effect = Offline
            self.assertIn("trouble", actions.get_news())
            self.assertIn("couldn't reach", actions.search_web("x"))

    def test_weather(self):
        place = {"results": [{"name": "Lagos", "country": "Nigeria", "latitude": 6.4, "longitude": 3.4}]}
        forecast = {"current": {"temperature_2m": 29.4, "weather_code": 2},
                    "daily": {"time": ["2026-12-28", "2026-12-29", "2026-12-30"], "weather_code": [95, 51, 0],
                              "temperature_2m_min": [27, 26, 26], "temperature_2m_max": [31, 30, 31],
                              "precipitation_probability_max": [94, 73, 0]}}
        requests = sys.modules["requests"]
        with patch.object(requests, "RequestException", OSError), patch.object(requests, "get") as get:
            get.return_value.json.side_effect = [place, forecast]
            said = actions.get_weather("Lagos")
            self.assertIn("In Lagos, Nigeria it is 29 degrees and partly cloudy", said)
            self.assertIn("Tomorrow: drizzle, 26 to 30 degrees, 73 percent", said)
            get.return_value.json.side_effect = [{}]
            self.assertIn("couldn't find", actions.get_weather("Nowhere"))
            get.side_effect = OSError
            self.assertIn("couldn't reach", actions.get_weather("Lagos"))

    def test_opens_installed_apps_only(self):
        installed = {"google chrome": "Chrome", "microsoft word": "Word", "wordpad": "WP", "whatsapp": "WA", "photos": "P"}
        with patch.object(apps, "_installed_apps", return_value=installed), patch("subprocess.Popen") as start:
            for heard, app in [("Chrome", "Chrome"), ("word", "Word"), ("whats app", "WA")]:
                actions.open_app(heard)
                self.assertEqual(start.call_args.args[0], ["explorer.exe", "shell:AppsFolder\\" + app])
            start.reset_mock()
            self.assertIn("couldn't find", actions.open_app("photoshop"))
            self.assertIn("Which app", actions.open_app(" "))
            start.assert_not_called()

    def test_finds_files_but_never_runs_programs(self):
        with tempfile.TemporaryDirectory() as home, patch.object(os.path, "expanduser", return_value=home), \
             patch.object(os, "startfile", create=True) as start:
            os.makedirs(os.path.join(home, "Downloads", "work"))
            for name in ["budget 2026.xlsx", "budget.exe", "budget.bat"]:
                open(os.path.join(home, "Downloads", "work", name), "w").close()
            self.assertIn("I found 3", actions.find_files("budget"))
            self.assertIn("no file", actions.find_files("..."))
            self.assertIn("budget 2026.xlsx", actions.open_file("budget"))
            self.assertEqual(start.call_count, 1)
            self.assertIn("no document", actions.open_file("budget exe"))
            self.assertEqual(start.call_count, 1)

    def test_secrets_are_hidden(self):
        with patch.dict(os.environ, {"MY_API_KEY": "plain-words-key"}):
            for text, secret in [("password: hunter2!", "hunter2"), ("My PIN is 4821", "4821"), ("API_KEY=abc", "abc"),
                                 ("use plain-words-key", "plain-words-key"), ("AIza" + "x" * 35, "xxx"),
                                 ("card 4242 4242 4242 4242", "4242"), ("Your OTP is 482913.", "482913")]:
                self.assertNotIn(secret, redact(text))
                self.assertIn("[hidden]", redact(text))
        for text in ["Call 08031234567 at 7:30", "The spinach is 4 dollars", "Order 1234567890123", "It is 29 degrees"]:
            self.assertEqual(redact(text), text)

    def test_basic_mode_answers_from_the_web(self):
        with patch.object(main.hud_server, "start_hud"), patch.object(engine, "speak") as speak, \
             patch.object(engine, "listen", side_effect=["who won the final", "brief me", "goodbye"]), \
             patch.object(actions, "search_web", return_value="Spain won"), \
             patch.object(actions, "daily_briefing", return_value="It is Sunday."), \
             patch.object(brain, "classify_intent", side_effect=lambda q: {"intent": "WEB_ANSWER"} if "won" in q else brain._local_classify(q)), \
             patch.object(brain, "get_ai_response", return_value="Spain, sir.") as reply:
            main.main()
        self.assertIn("Spain won", reply.call_args_list[0].args[0])
        said = [c.args[0] for c in speak.call_args_list]
        self.assertIn("Spain, sir.", said)
        self.assertIn("It is Sunday.", said)


class Saved(unittest.TestCase):
    """Reminders and to-dos, in a folder of their own."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)

    def test_times(self):
        now = datetime.datetime(2026, 12, 28, 15, 0)  # a Monday
        for text, expected in [
            ("in 20 minutes", "28 15:20"), ("10 minutes", "28 15:10"), ("a 10-minute timer", "28 15:10"),
            ("in an hour", "28 16:00"), ("in half an hour", "28 15:30"), ("in 2 hours and 15 minutes", "28 17:15"),
            ("in an hour and a half", "28 16:30"), ("in 1.5 hours", "28 16:30"), ("in 3 days", "31 15:00"),
            ("at 7", "28 19:00"), ("at 2", "29 02:00"), ("at 7:30", "28 19:30"), ("at 7 am", "29 07:00"),
            ("7:30 p.m.", "28 19:30"), ("by 5 o'clock", "28 17:00"), ("at noon", "29 12:00"),
            ("at midnight", "29 00:00"), ("at 12 am", "29 00:00"), ("at 12:15 pm", "29 12:15"),
            ("tonight", "28 20:00"), ("tonight at 9", "28 21:00"), ("tomorrow", "29 09:00"),
            ("tomorrow at 7", "29 07:00"), ("tomorrow at 3", "29 15:00"), ("at 6:30 am tomorrow", "29 06:30"),
            ("on friday at 5 pm", "01 17:00"), ("monday at 9 am", "04 09:00"), ("19:45", "28 19:45"),
            ("2026-12-30 08:00", "30 08:00"),
            ("today at 9 am", None), ("2026-12-01", None), ("at 25:00", None), ("soon", None), ("buy 3 eggs", None),
            ("in a month", None),
        ]:
            with self.subTest(text):
                due = reminders.parse_when(text, now)[0]
                self.assertEqual(due and due.strftime("%d %H:%M"), expected)

    def test_reminder_from_one_sentence(self):
        for sentence in ["jarvis, remind me to call mum in 20 minutes", "in 20 minutes remind me to call mum",
                         "remind me in 20 minutes to call mum"]:
            self.assertTrue(actions.remind_from_speech(sentence).endswith(": call mum."), sentence)
        self.assertIn("I need a time", actions.remind_from_speech("remind me to call mum"))
        self.assertIn("No reminder was set", actions.set_reminder("call mum", "whenever"))
        self.assertEqual(len(reminders._load()), 3)

    def test_due_reminders_are_said_once_even_after_a_restart(self):
        actions.set_reminder("call mum", "in 1 hour")
        actions.set_alarm("tomorrow at 9 am")
        self.assertIn("call mum", actions.list_reminders())
        items = reminders._load()
        items[0]["due"] = "2026-01-02T09:00:00"  # came due while Jarvis was closed
        reminders._save(items)
        with patch.object(engine, "speak") as speak, patch.object(time, "sleep"):
            reminders._announce_due()
            reminders._announce_due()
        speak.assert_called_once()
        self.assertIn("missed this", speak.call_args.args[0])
        self.assertIn("call mum", speak.call_args.args[0])
        self.assertFalse(engine.announcing)
        self.assertEqual(len(reminders._load()), 1)

    def test_cancel_needs_one_match(self):
        actions.set_reminder("call mum", "in 1 hour")
        actions.set_reminder("call the bank", "in 2 hours")
        actions.start_pomodoro(25)
        self.assertIn("more than one", actions.cancel_reminder("call"))
        self.assertIn("no reminder matches", actions.cancel_reminder("dentist"))
        self.assertIn("call mum", actions.cancel_reminder("my reminder to call mum"))
        self.assertIn("focus session", actions.cancel_reminder("the timer"))
        self.assertEqual([i["text"] for i in reminders._load()], ["a reminder: call the bank"])
        self.assertIn("all 1", actions.cancel_reminder("all my reminders"))

    def test_damaged_file_is_kept(self):
        with open(reminders.FILE, "w") as f:
            f.write("{oops")
        self.assertIn("no reminders", actions.list_reminders())
        self.assertTrue(os.path.exists(reminders.FILE + ".damaged"))

    def test_todos_can_be_ticked_off(self):
        for item in ["buy milk", "buy bread", "call mum"]:
            actions.add_todo(item)
        self.assertEqual(actions.read_todos(), "You have 3 on your to-do list: buy milk. buy bread. call mum.")
        self.assertIn("more than one", actions.complete_todo("buy"))
        self.assertIn("leaves 2", actions.complete_todo("Milk"))
        self.assertIn("no item", actions.complete_todo("milk"))
        self.assertNotIn("milk", actions.read_todos())


class BackToLive(unittest.TestCase):
    def test_only_one_jarvis_runs(self):
        requests = sys.modules["requests"]
        with patch.object(requests, "RequestException", OSError), patch.object(requests, "get") as get:
            get.return_value.json.return_value = {"status": "listening"}
            self.assertTrue(main.already_running())
            get.return_value.json.return_value = {"other": "program"}
            self.assertFalse(main.already_running())
            get.side_effect = OSError
            self.assertFalse(main.already_running())

    def test_waits_for_the_internet(self):
        with patch.object(main.socket, "create_connection", side_effect=[OSError, OSError, MagicMock()]) as connect, \
             patch.object(main.time, "sleep"):
            main.wait_for_internet()
        self.assertEqual(connect.call_count, 3)

    def test_live_voice_is_tried_again_later(self):
        with patch.object(main.hud_server, "start_hud"), patch.object(brain, "client", MagicMock()), \
             patch.object(main, "wait_for_internet"), \
             patch.object(conversation, "run", side_effect=[ConnectionError("quota"), ConnectionError("quota"), None]) as run, \
             patch.object(main.time, "monotonic", side_effect=[0, 60, 1900, 1900, 1960, 3800]), \
             patch.object(engine, "listen", return_value="none") as listen:
            main.main()
        self.assertEqual([c.args for c in run.call_args_list], [(False,), (True,), (True,)])
        self.assertEqual(listen.call_count, 3)


class BrokenMic(unittest.TestCase):
    def test_hud_input_still_works(self):
        sr.Microphone.side_effect = AttributeError("Could not find PyAudio")
        with patch.object(engine, "report_state"):
            timer = engine.threading.Timer(0.5, engine.push_hud_input, ["Hello"])
            start = time.time()
            timer.start()
            self.assertEqual(engine.listen(), "hello")
            self.assertGreaterEqual(time.time() - start, 0.4)


def spoken(user="", jarvis="", audio=b"", done=False, interrupted=False):
    """A server message shaped like the Live API's."""
    part = SimpleNamespace(inline_data=SimpleNamespace(data=audio))
    return SimpleNamespace(session_resumption_update=None, tool_call=None, go_away=None,
                           server_content=SimpleNamespace(
                               interrupted=interrupted, turn_complete=done,
                               generation_complete=done,
                               input_transcription=SimpleNamespace(text=user),
                               output_transcription=SimpleNamespace(text=jarvis),
                               model_turn=SimpleNamespace(parts=[part])))


class LiveConversation(unittest.IsolatedAsyncioTestCase):
    async def test_power_needs_a_yes_after_the_request(self):
        for reply, expected in [("yes please", ["restart"]), ("no", []), ("yesterday", [])]:
            talk = conversation.Conversation()
            with patch.object(actions, "system_state") as power:
                talk.handle(None, spoken(user="Jarvis, restart the computer"))
                await talk.run_tool("power_control", {"action": "restart"})
                talk.handle(None, spoken(jarvis="Shall I?", done=True))
                power.assert_not_called()
                talk.handle(None, spoken(user=reply, done=True))
                talk.handle(None, spoken(user="yes", done=True))
                self.assertEqual([c.args[0] for c in power.call_args_list], expected)

    async def says_yes_to_click(self, talk):
        """Whether a click on Send goes through now."""
        done = []

        def click(name, app="", risky=False, confirmed=None):
            if confirmed != ("click", name, 1):
                return actions.NeedsYes(("click", name, 1), f"Shall I click {name}?")
            done.append(name)
            return "Clicked"
        with patch.dict(conversation.TOOLS, {"click_control": ("", {}, click)}), \
             patch.object(conversation.asyncio, "sleep", AsyncMock()):
            # A "confirmed" made up by the model must not count
            await talk.run_tool("click_control", {"name": "Send", "confirmed": ("click", "Send", 1)})
        return bool(done)

    async def test_risky_clicks_need_a_spoken_yes(self):
        for reply, allowed in [("Yes.", True), ("Jarvis, yes please", True), ("no", False), ("yesterday", False),
                               ("yes, no wait", False), ("what does it say?", False)]:
            with self.subTest(reply):
                talk = conversation.Conversation()
                talk.handle(None, spoken(user="Jarvis, yes, send it"))
                self.assertFalse(await self.says_yes_to_click(talk))
                self.assertFalse(await self.says_yes_to_click(talk))  # repeated before he has even asked
                talk.handle(None, spoken(jarvis="Shall I click Send?", done=True))
                talk.handle(None, spoken(user=reply))
                self.assertEqual(await self.says_yes_to_click(talk), allowed)
                talk.handle(None, spoken(done=True))
                talk.handle(None, spoken(user="yes"))
                if allowed:  # one yes is good for one click
                    self.assertFalse(await self.says_yes_to_click(talk))

    async def test_a_yes_does_not_carry_over_to_another_button(self):
        talk, seen = conversation.Conversation(), []
        talk.attend()
        talk.pending_click, talk.asked, talk.user_text = ("click", "Send", 1), True, "yes"

        def click(name, confirmed=None):
            seen.append(confirmed)
            return actions.NeedsYes(("click", name, 1), "Shall I click Delete?")
        with patch.dict(conversation.TOOLS, {"click_control": ("", {}, click)}):
            self.assertIn("Not done yet", await talk.run_tool("click_control", {"name": "Delete"}))
        self.assertEqual(seen, [("click", "Send", 1)])  # the button's own key no longer matches
        self.assertEqual(talk.pending_click, ("click", "Delete", 1))
        self.assertFalse(talk.asked)

    async def test_only_responds_when_spoken_to(self):
        talk = conversation.Conversation()
        call = SimpleNamespace(id="1", name="clear_todos", args={})
        with patch.dict(conversation.TOOLS, {"clear_todos": ("", {}, MagicMock(return_value="ok"))}) as tools:
            # Speech meant for someone else: no sound, no action, and an overheard yes confirms nothing
            talk.pending_power = "shutdown"
            talk.pending_click, talk.asked = ("click", "Send", 1), True
            talk.handle(None, spoken(user="yes, put the rice on", audio=b"\1\1"))
            await talk.answer_tool(AsyncMock(), call)
            tools["clear_todos"][2].assert_not_called()
            self.assertFalse(await self.says_yes_to_click(talk))
            with patch.object(actions, "system_state") as power:
                talk.handle(None, spoken(done=True))
                power.assert_not_called()
            self.assertFalse(talk.speaker.active)
            self.assertFalse(talk.held)

            # A reply that beats its transcript is held, then played once the name arrives
            talk.handle(None, spoken(audio=b"\1\1"))
            self.assertFalse(talk.speaker.active)
            talk.handle(None, spoken(user="Jarvis, clear my list"))
            self.assertTrue(talk.speaker.active)
            await talk.answer_tool(AsyncMock(), call)
            tools["clear_todos"][2].assert_called_once()

        # Follow-ups need no name until the pause is over
        talk.handle(None, spoken(done=True))
        talk.speaker.clear()
        talk.attentive_until = float("-inf")
        for silence, expected in [(5, True), (11, False)]:
            talk.speaker.last_audio = time.monotonic() - silence
            self.assertEqual(talk.attentive, expected)

    async def test_told_to_be_quiet_he_says_nothing(self):
        for order in ["Jarvis, be quiet.", "Shut the hell up.", "Quiet!"]:
            talk = conversation.Conversation()
            talk.attend()
            talk.speaker.add(b"\1\1")
            talk.handle(None, spoken(user=order))
            talk.handle(None, spoken(jarvis="Understood, sir.", audio=b"\1\1", done=True))
            self.assertFalse(talk.speaker.active, order)
            self.assertFalse(talk.attentive, order)
            talk.handle(None, spoken(user="Jarvis, hello", audio=b"\1\1"))
            self.assertTrue(talk.speaker.active, order)
        self.assertFalse(engine.wants_quiet("find me a quiet cafe"))

    async def test_exchanges_are_saved_but_overheard_speech_is_not(self):
        with patch.object(memory_client, "enabled", True), patch.object(memory_client, "save_turn") as save:
            talk = conversation.Conversation()
            talk.handle(None, spoken(user="private chat", jarvis="Hm", done=True))
            talk.handle(None, spoken(user="Jarvis, hello", jarvis="Good day.", done=True))
            await asyncio.sleep(0.05)
        save.assert_called_once_with("Jarvis, hello", "Good day.")

    def test_memory_outage_does_not_stop_jarvis(self):
        with patch.object(memory_client, "_call", side_effect=OSError("offline")):
            self.assertEqual(memory_client.briefing(), "")
            memory_client.save_turn("hello", "hi")

    def test_briefing_includes_facts_and_recent_turns(self):
        data = {"memories": [{"id": 7, "fact": "Prefers tea"}],
                "turns": [{"at": "2026-12-26T17:00:00.000Z", "said": "second", "reply": "b"},
                          {"at": "2026-12-26T16:00:00.000Z", "said": "first", "reply": "a"}]}
        with patch.object(memory_client, "_call", return_value=data):
            text = memory_client.briefing()
        self.assertIn("7. Prefers tea", text)
        self.assertLess(text.index("first"), text.index("second"))

    async def test_connects_at_start_then_only_when_someone_speaks(self):
        quiet, loud = b"\x10\0" * 640, b"\0\x20" * 640
        connections, sent, expired = [], [], asyncio.Event()

        class Session:
            async def __aenter__(self):
                connections.append("open")
                return self

            async def __aexit__(self, *_):
                connections.append("closed")

            async def send_realtime_input(self, audio=None, text=None):
                sent.append(audio.data if audio else text)

            async def receive(self):
                await expired.wait()
                expired.clear()
                yield MagicMock(session_resumption_update=None, tool_call=None, server_content=None, go_away=True)

        client = MagicMock()
        client.aio.live.connect.side_effect = lambda **_: Session()
        with patch.object(memory_client, "enabled", False), patch.object(conversation, "IDLE_AFTER", 0.3), \
                patch.object(conversation.types, "Blob", lambda data, mime_type: MagicMock(data=data)):
            talk = conversation.Conversation()
            job = asyncio.create_task(talk.run(client))
            try:
                await asyncio.sleep(0.15)
                self.assertEqual(connections, ["open"])  # ready before anyone speaks
                expired.set()
                await asyncio.sleep(1.3)
                self.assertEqual(connections, ["open", "closed"])
                connections.clear()
                for _ in range(100):
                    talk.hear(quiet)
                talk.hear(loud)  # a click
                await asyncio.sleep(0.15)
                self.assertEqual(connections, [])
                for _ in range(8):
                    talk.hear(loud)
                await asyncio.sleep(0.15)
                self.assertEqual(connections, ["open"])
                self.assertEqual(sent.count(loud), 9)  # nothing said before connecting is lost
                self.assertLess(len(sent), 40)
                await asyncio.sleep(0.4)
                self.assertEqual(connections, ["open"])  # quiet alone does not end it
                expired.set()
                await asyncio.sleep(2.3)
                self.assertEqual(connections, ["open", "closed"])  # nor does an empty room reopen it
                conversation.engine.push_hud_input("hello")
                await asyncio.sleep(0.15)
                self.assertEqual(connections[2:], ["open"])
                self.assertIn("hello", sent)
                self.assertFalse(job.done())
            finally:
                job.cancel()
                await asyncio.gather(job, return_exceptions=True)

    async def test_failed_start_waits_for_speech(self):
        client = MagicMock()
        client.aio.live.connect.side_effect = ConnectionError("offline")
        with patch.object(memory_client, "enabled", False):
            job = asyncio.create_task(conversation.Conversation().run(client))
            await asyncio.sleep(1.5)
            self.assertFalse(job.done())
            self.assertEqual(client.aio.live.connect.call_count, 1)
            job.cancel()
            await asyncio.gather(job, return_exceptions=True)

    async def test_no_waiting_after_a_sudden_drop_or_a_refused_resume(self):
        for ending in [RuntimeError("1006 dropped"), ConnectionError("due for renewal")]:
            with self.subTest(ending):
                talk, client, tried = conversation.Conversation(), MagicMock(), []
                talk.resume_handle = "old"
                talk.converse = AsyncMock(side_effect=[ending, None])

                def connect(**_):
                    tried.append(talk.resume_handle)
                    if len(tried) > 1 and talk.resume_handle:
                        raise RuntimeError("1008 already connected to an existing client")
                    session = MagicMock()
                    session.__aenter__, session.__aexit__ = AsyncMock(), AsyncMock(return_value=False)
                    return session
                client.aio.live.connect.side_effect = connect
                engine.push_hud_input("hello")  # someone wants him throughout
                with patch.object(memory_client, "enabled", False), \
                     patch.object(conversation.asyncio, "sleep", AsyncMock()) as sleep:
                    await talk.run(client)
                engine.pop_hud_input()
                self.assertEqual(tried, ["old", None])
                self.assertFalse([c for c in sleep.await_args_list if c.args[0] >= 1])

    async def test_waking_from_sleep_drops_the_dead_connection(self):
        talk = conversation.Conversation()
        clock = SimpleNamespace(monotonic=MagicMock(side_effect=[0, 0, 0, 600]))
        with patch.object(conversation, "time", clock), patch.object(talk, "show_status"), \
             self.assertRaisesRegex(RuntimeError, "asleep"):
            await asyncio.wait_for(talk.watch_hud(AsyncMock()), 2)

    async def test_retry_gives_up_at_once(self):
        client = MagicMock()
        client.aio.live.connect.side_effect = ConnectionError("quota")
        with patch.object(memory_client, "enabled", False), self.assertRaises(ConnectionError):
            await conversation.Conversation().run(client, retry=True)
        self.assertEqual(client.aio.live.connect.call_count, 1)

    async def test_a_spoken_reminder_is_not_heard_as_the_user(self):
        talk = conversation.Conversation()
        with patch.object(engine, "announcing", True):
            for _ in range(20):
                talk.hear(b"\0\x20" * 640)
        self.assertFalse(talk.wanted)
        self.assertTrue(talk.mic.empty())

    async def test_typed_quiet_cuts_him_off(self):
        talk, session = conversation.Conversation(), AsyncMock()
        talk.attend()
        talk.speaker.add(b"\1\1")
        engine.push_hud_input("be quiet")
        job = asyncio.create_task(talk.watch_hud(session))
        await asyncio.sleep(0.02)
        job.cancel()
        self.assertFalse(talk.speaker.active)
        self.assertFalse(talk.attentive)
        session.send_realtime_input.assert_not_called()

    async def test_tool_results_are_redacted(self):
        talk, session = conversation.Conversation(), AsyncMock()
        talk.attend()
        with patch.dict(conversation.TOOLS, {"read_notes": ("", {}, lambda: "password: hunter2")}), \
             patch.object(conversation.types, "FunctionResponse") as sent:
            await talk.answer_tool(session, SimpleNamespace(id="1", name="read_notes", args={}))
        self.assertEqual(sent.call_args.kwargs["response"], {"result": "password: [hidden]"})

    async def test_a_repeated_call_closes_one_tab(self):
        talk, close = conversation.Conversation(), MagicMock(return_value="ok")
        with patch.dict(conversation.TOOLS, {"close_tab": ("", {}, close)}):
            for name in ["youtube", "youtube", "news"]:
                await talk.run_tool("close_tab", {"name": name})
        self.assertEqual([c.kwargs["name"] for c in close.call_args_list], ["youtube", "news"])

    async def test_steady_noise_is_not_speech(self):
        talk = conversation.Conversation()
        for _ in range(500):
            talk.hear(b"\0\x06" * 640)
        self.assertFalse(talk.wanted)

    async def test_filler_gets_no_reply(self):
        for text, answered in [("Uh", False), ("Okay, good.", False), ("All right.", False),
                               ("Good morning", True), ("Okay, what time is it?", True), ("Yes", True)]:
            talk = conversation.Conversation()
            talk.attend()
            with patch.object(memory_client, "enabled", True), patch.object(memory_client, "save_turn") as save:
                talk.handle(None, spoken(user=text))
                talk.handle(None, spoken(jarvis="Indeed.", audio=b"xx", done=True))
                await asyncio.sleep(0.05)
            self.assertEqual(bool(talk.speaker._buffer), answered, text)
            self.assertEqual(save.called, answered, text)

    def test_name_is_recognised(self):
        for text in ["Jarvis, hello", "hey jarvis's", "Okay Javis", "Jervis?"]:
            self.assertTrue(engine.says_name(text), text)
        for text in ["Travis is here", "put the rice on", "java is fun"]:
            self.assertFalse(engine.says_name(text), text)

    async def test_interruption_silences_jarvis(self):
        talk = conversation.Conversation(headphones=True)
        talk.attend()
        talk.handle(None, spoken(audio=b"\1" * 9600))
        self.assertTrue(talk.speaker.active)
        talk.handle(None, spoken(interrupted=True))
        self.assertFalse(talk.speaker.active)

    async def test_network_gap_does_not_end_the_reply(self):
        talk = conversation.Conversation()
        talk.attend()
        talk.handle(None, spoken(audio=b"\1\1"))
        talk.speaker.callback(None, 1, None, None)
        talk.speaker.last_audio = float("-inf")
        self.assertTrue(talk.speaker.active)
        talk.handle(None, spoken(done=True))
        self.assertFalse(talk.speaker.active)

    async def test_hud_gets_levels_and_muted_mic_warning(self):
        talk = conversation.Conversation()
        state = conversation.hud_server.jarvis_state = {}
        talk.mic_heard_at -= 10
        talk.attend()
        talk.hear(b"\x01\x00" * 4)
        job = asyncio.create_task(talk.watch_hud(None))
        await asyncio.sleep(0.02)
        self.assertTrue(state["mic_silent"])
        talk.hear(b"\x00\x40" * 4)
        await asyncio.sleep(0.1)
        job.cancel()
        self.assertFalse(state["mic_silent"])
        self.assertEqual(state["levels"], {"you": 0.5, "jarvis": 0})

    async def test_mic_is_muted_only_on_open_speakers(self):
        for headphones, sent in [(False, bytes(4)), (True, b"loud")]:
            talk = conversation.Conversation(headphones)
            talk.speaker.add(b"\1\1")
            talk.hear(b"loud")
            with patch.object(conversation.types, "Blob") as blob:
                job = asyncio.create_task(talk.send_mic(AsyncMock()))
                await asyncio.sleep(0.01)
                job.cancel()
            self.assertEqual(blob.call_args.kwargs["data"], sent)

    def test_tool_parameters_match_their_functions(self):
        for name, (_, params, function) in conversation.TOOLS.items():
            with self.subTest(name):
                inspect.signature(function).bind(**params)


if __name__ == "__main__":
    unittest.main()
