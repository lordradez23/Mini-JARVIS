# Mini JARVIS
### *Just A Rather Very Intelligent System*

A voice assistant for Windows, inspired by Iron Man's JARVIS. Say his name and talk to him: he answers out loud in about a second, controls your PC, and remembers what you told him last week.

---

## Contents

- [What he can do](#what-he-can-do)
- [Quick start](#quick-start)
- [Talking to Jarvis](#talking-to-jarvis)
- [Things to ask](#things-to-ask)
- [The HUD](#the-hud)
- [Long-term memory](#long-term-memory)
- [Privacy and safety](#privacy-and-safety)
- [Settings](#settings)
- [How it works](#how-it-works)
- [Basic mode](#basic-mode)
- [Troubleshooting](#troubleshooting)
- [Tests](#tests)

---

## What he can do

- **Real conversation.** Speech goes straight to Gemini Live and speech comes back, so there is no pause to turn your words into text first.
- **Answers only when spoken to.** He ignores other people, phone calls and the television until he hears his name.
- **Controls your PC.** Any installed app, volume, brightness, music, files, notes and more, in the middle of a conversation.
- **Reminds you on time.** Reminders, alarms and focus timers survive a restart. If one came due while he was closed, he tells you when he next starts.
- **Sees your screen when you ask.** "What does this error mean?" sends him one picture of it.
- **Works inside apps.** He clicks buttons, types into boxes, and uses menus, one step at a time. He asks for a spoken "yes" before anything that looks like sending, buying, paying or deleting.
- **Has moods, and notices yours.** He can be cheerful, dry, worried or mildly annoyed, and he is gentler when you sound stressed or tired.
- **Hides secrets.** Common passwords, keys, card numbers and codes are removed from command results before they go to Google.
- **Remembers you.** An optional private database keeps your conversations and the facts you share, and he uses them the next time you talk.
- **One simple screen.** A single ring in your browser that changes shape with his voice.
- **Goes easy on the free quota.** He connects to Google once when he starts, so his first reply is quick. When a session ends, he reconnects only if someone speaks.
- **Has a personality.** Dry, British, brief and loyal.

---

## Quick start

You need Windows, Python 3.13, a microphone and a free [Gemini API key](https://aistudio.google.com/app/apikey).

```powershell
git clone https://github.com/lordradez23/Mini-JARVIS.git
cd Mini-JARVIS
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create a file called `.env` in the project folder:

```env
GEMINI_API_KEY=your_key_here
```

Then start him:

```powershell
python main.py
```

To start him without the terminal, make a shortcut to `.venv\Scripts\python.exe` with `main.py` as its argument and the project folder as "Start in". Put a copy in the folder that `shell:startup` opens, and he starts whenever you sign in to Windows. Starting him twice is safe: the second one closes itself.

When you see `Live conversation: say "Jarvis" to start talking`, say **"Jarvis, what time is it?"**

---

## Talking to Jarvis

| To do this | Say or do this |
|---|---|
| Start | Say "Jarvis" with your question |
| Carry on | Just keep talking. You don't need his name for 10 seconds after he speaks |
| Silence him | "Be quiet." He stays silent until you next say his name |
| Cut him off | Press **Escape** on the HUD page while he is talking |
| Close him | Tell him you're finished |
| Type instead | Open the [HUD](#the-hud) and start typing |

**Speakers or headphones?** On speakers, he stops listening while he talks so that he doesn't hear himself. If you wear headphones, set `JARVIS_HEADPHONES=1` and you can interrupt him mid-sentence.

---

## Things to ask

You don't need exact phrases.

| Area | Examples |
|---|---|
| **Questions** | "What is the capital of Japan?", "Tell me about black holes" |
| **Live web answers** | "Who is the president of Ghana?", "What's the latest on the World Cup?" |
| **Daily briefing** | "Give me my briefing" (date, weather, headlines, reminders and to-dos) |
| **Time, weather and news** | "What's today's date?", "Will it rain in Lagos tomorrow?", "Any news about the Super Eagles?" |
| **Apps** | "Open WhatsApp", "Open Word", "Close LinkedIn" |
| **Web** | "Search YouTube for lo-fi music", "Open github.com", "Close this tab", "Close the YouTube tab" |
| **Sound and music** | "Set the volume to 40", "Mute", "Pause the music", "Next track" |
| **Files** | "Create a text file called ideas", "Open my Downloads", "Open the school folder", "Find my budget file", "Open the budget document" |
| **Notes and to-dos** | "Note down: buy groceries", "Add 'call the bank' to my to-do list", "Read my to-dos", "Tick off call the bank" |
| **Clipboard and email** | "What's on my clipboard?", "Draft an email to Ada" (he opens a draft and never sends it) |
| **Reminders and timers** | "Remind me to call Mum at 7", "What are my reminders?", "Cancel the bank reminder", "Wake me at 6:30 tomorrow", "Start a 25-minute focus timer" |
| **Your PC** | "How's my CPU?", "How much disk space is left?", "Set the brightness to 60", "Lock my PC", "Take a screenshot" |
| **Inside apps** | "What can I click here?", "Click File", "Type 'on my way' in the message box", "Press Enter" |
| **Your screen** | "What's on my screen?", "What does this error mean?" |
| **Maths and games** | "What's 15 times 47?", "Flip a coin", "Roll a dice" |
| **Memory** | "Remember that I prefer tea", "What did we say about my project?", "Forget that" |
| **Power** | "Shut down the PC" (he asks you to say yes first) |

He can open any app in your Start menu. Closing works like clicking the X: apps can still ask about unsaved work, and some, such as Spotify or Claude, may stay in the system tray. By voice, he opens only documents, pictures, music and videos, never a program or script file.

---

## The HUD

While Jarvis is running, open **http://127.0.0.1:5000**.

You'll see one ring. It is still while he listens and bends with his voice when he speaks. To type to him, start typing anywhere on the page and press **Enter**; **Escape** closes the box, or cuts him off if he is talking. That works in live conversation, not in basic mode. He still answers out loud.

The page also warns you when your microphone is silent, for example because Windows has it muted.

---

## Long-term memory

Memory is optional. The `memory/` folder is a small private website with a Postgres database. With it, Jarvis:

- saves each exchange he takes part in, but not speech he ignores
- keeps lasting facts, such as your name, plans and preferences
- starts each conversation already knowing those facts and your latest exchanges
- searches older conversations when you ask about them

You can read, search and delete everything on the site. It works on a phone too.

**To host your own on Vercel:**

1. Create a Vercel project from this repo with **Root Directory** set to `memory`.
2. In the project's Storage tab, add a **Neon** Postgres database. This sets `DATABASE_URL`.
3. Make a random key of at least 32 characters and add it to the project's environment variables as `JARVIS_MEMORY_KEY`.
4. Redeploy, then add the site's address and the same key to `.env`:

```env
JARVIS_MEMORY_URL=https://your-project.vercel.app
JARVIS_MEMORY_KEY=your_long_random_key
```

Open the site and sign in with that key. **Anyone who has the key can read your conversations**, so treat it like a password. The site's "Copy sign-in link" button makes a link that signs in with your key, so don't share it either.

Memory works in live conversation, not in basic mode.

---

## Privacy and safety

- **What Google hears.** Jarvis connects as soon as he starts and stays connected until Google ends the session. After that he sends nothing until someone speaks, then reconnects. While connected, everything the microphone picks up goes to Google, including speech he ignores and the second before he connected. So do the results of commands, such as your notes or clipboard text.
- **Hidden first.** Jarvis replaces passwords, keys, card numbers and codes in command results with `[hidden]`. He recognises common formats only, so an unusual one can slip through. What you say or type yourself is not filtered.
- **Your screen.** He takes a picture only when you ask about your screen, sends it to Google and doesn't save it. Nothing in the picture is hidden, so close anything private first.
- **Your location.** For local weather, [ipwho.is](https://ipwho.is) estimates your city from your internet address.
- **To stop him listening,** mute your microphone or close him. "Be quiet" only stops him replying.
- **Power needs a yes.** In live conversation, shutting down, restarting or sleeping needs a clear "yes" from you.
- **Risky clicks need a yes.** Jarvis checks each button's label for words such as send, pay, delete, OK or allow, and Google's model can flag others. He then waits for your spoken "yes", which works for one click only. A button with no label or in another language may not be recognised, so stay near the screen. Enter always needs a yes outside a search box.
- **No passwords.** He won't type into a password box.
- **Labels go to Google.** When he works inside an app, the names of its buttons and boxes are sent, with common secrets hidden.
- **No surprise windows.** He is told not to open websites, apps or folders unless you ask.
- **No overwriting.** If a file with that name is already on your Desktop, he leaves it alone.
- **Keep `.env` private.** It holds your keys. Git already ignores it.

---

## Settings

All settings go in `.env`. Only the first is needed for live conversation.

| Setting | What it does |
|---|---|
| `GEMINI_API_KEY` | Turns on live conversation |
| `JARVIS_HEADPHONES` | Set to `1` to interrupt him by voice when you wear headphones |
| `JARVIS_MEMORY_URL` | Address of your memory site |
| `JARVIS_MEMORY_KEY` | Key for your memory site |

---

## How it works

```
 microphone ──▶ conversation.py ◀──▶ Gemini Live
                  │    │    │
      speakers ◀──┘    │    └──▶ actions/          controls the PC
                       │
                       ├──▶ memory_client.py ──▶ memory/ site ──▶ Postgres
                       │
                       └──▶ hud_server.py ◀──▶ browser, 127.0.0.1:5000
```

1. `conversation.py` listens to the microphone. It learns the room's background noise, so a fan or a single click doesn't count as speech.
2. It connects to Gemini Live straight away. If it has to reconnect later, it sends the last second too, so the first word isn't lost.
3. Gemini answers with speech, and can call the functions in `actions/`.
4. Jarvis plays a reply only if you said his name or were already talking with him.
5. When Google ends the session, he waits for speech again before reconnecting. If the break is short, the conversation carries on where it stopped. After a sudden drop, or when the PC wakes from sleep, he starts a new one straight away.

| File | Purpose |
|---|---|
| `main.py` | Starts everything, and runs basic mode |
| `conversation.py` | Live voice conversation |
| `brain.py` | Personality, and command recognition for basic mode |
| `engine.py` | Basic mode's voice and listening, and typed input |
| `actions/` | Everything Jarvis can do on the PC, including reminders |
| `safety.py` | Hides secrets before text goes to Google |
| `hud_server.py`, `templates/`, `static/` | The HUD |
| `memory_client.py` | Saves and recalls memories |
| `memory/` | The memory website and its database code |
| `tests/` | Automated tests |

The other scripts in the main folder are older checks for audio, keys and speech. Some print part of your API key, so don't share their output.

---

## Basic mode

Without a Gemini key, or after three failed connections in a row, Jarvis switches to basic mode. He tries live conversation again every 30 minutes, or when you restart him.

- He uses the Windows voice and takes one command at a time.
- Recognising speech still needs the internet. Without it, type in the HUD.
- Time, reminders, alarms, volume, screenshots and other PC commands work without Gemini.
- He can also convert units and play rock paper scissors here.
- "Goodbye", "exit", "shut up" and "be quiet" all close him here.

---

## Troubleshooting

**He doesn't hear me.** Open the HUD. If it says the microphone is silent, go to **Settings > System > Sound > Input** and click the crossed-out microphone, or press the microphone key on your keyboard.

**`exceeded your current quota`.** You've used up Google's free limit, which is about 20 requests a day for this model. It resets at midnight Pacific time. Check yours at [AI Studio](https://aistudio.google.com/rate-limit), then restart Jarvis after the reset, or let him reconnect by himself.

**The quota runs out quickly.** Constant voices, such as a television, make him reconnect after every session ends. Mute the microphone or close him when you don't need him.

**He suddenly sounds robotic.** He has dropped to basic mode. Look for lines starting with `[Live]` in the terminal, then restart him. Reminders always use this voice, because it costs no quota.

**He doesn't remember things.** Look for lines starting with `[Memory]`, and check that `JARVIS_MEMORY_URL` starts with `https://`.

**The HUD doesn't load.** Check that `main.py` is still running and that no other program is using port 5000.

---

## Tests

```powershell
python tests/test_fixes.py
```

They need no API key and don't use your quota. To test the memory site, with Node.js 24:

```powershell
cd memory
npm install
npm test
```

---

## License

For personal and educational use. Inspired by Marvel's Iron Man; not affiliated with Marvel.

The web search, news feed and daily briefing are modelled on [OpenJarvis](https://github.com/open-jarvis/OpenJarvis) (Apache 2.0). Web searches go to [You.com](https://you.com), which briefly refuses them if you make several close together. Headlines come from the BBC and Google News, and weather from [Open-Meteo](https://open-meteo.com).

`safety.py` is adapted from [OpenUltron](https://github.com/codeWithNitish01/OpenUltron) (Apache 2.0); see [licenses](licenses/README.md). Saved reminders were inspired by [aboell/jarvis-assistant](https://github.com/aboell/jarvis-assistant), and returning to live voice by [RustamovAkrom/JARVIS](https://github.com/RustamovAkrom/JARVIS). No code was copied from those two.
