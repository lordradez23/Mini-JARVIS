"""Run with: python -m unittest discover tests   (no mic, API key or packages needed)"""
import asyncio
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

    def test_close_app_rejects_shell_and_wildcards(self):
        with patch("subprocess.run") as run, patch("os.system") as shell:
            for bad in ["x & calc", "*", "a|b", ""]:
                actions.close_app(bad)
            run.assert_not_called()
            actions.close_app("notepad")
            self.assertEqual(run.call_args.args[0], ["taskkill", "/F", "/IM", "notepad.exe"])
            run.return_value.returncode = 128
            self.assertIn("Nothing was closed", actions.close_app("browser"))
            shell.assert_not_called()

    def test_news_search_and_briefing(self):
        class Offline(Exception):
            pass
        requests = sys.modules["requests"]
        feed = b"<rss><channel><title>BBC</title>" + b"".join(b"<item><title>Story %d</title></item>" % n for n in range(5)) + b"</channel></rss>"
        with patch.object(requests, "RequestException", Offline), patch.object(requests, "get") as get:
            get.return_value = MagicMock(status_code=200, content=feed, text="Lagos: +30C")
            self.assertEqual(actions.get_news(), "Top headlines from the BBC: Story 0. Story 1. Story 2.")
            briefing = actions.daily_briefing()
            self.assertIn("Lagos: +30C", briefing)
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

    async def test_only_responds_when_spoken_to(self):
        talk = conversation.Conversation()
        call = SimpleNamespace(id="1", name="clear_todos", args={})
        with patch.dict(conversation.TOOLS, {"clear_todos": ("", {}, MagicMock(return_value="ok"))}) as tools:
            # Speech meant for someone else: no sound, no action, and an overheard yes confirms nothing
            talk.pending_power = "shutdown"
            talk.handle(None, spoken(user="yes, put the rice on", audio=b"\1\1"))
            await talk.answer_tool(AsyncMock(), call)
            tools["clear_todos"][2].assert_not_called()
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
