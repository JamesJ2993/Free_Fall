# Freefall

**Talk to Claude and watch it use your Windows PC.**

Hold a key, say what you want ("open Excel and make a column chart from this table", "find last week's invoice email and save the PDF to Downloads"), and let go. Claude looks at your screen, moves the mouse, types, checks its work, and tells you out loud when it's done. You can talk over it to change direction, and you can stop it at any time.

Freefall was inspired by the voice-driven computer assistants announced in late 2026. It is an independent open-source project built on the [Claude API](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool). It is not affiliated with OpenAI.

---

## What it does

| | |
|---|---|
| 🎙️ **Listens** | Hold **Ctrl + Alt + Space**, speak, release. Speech is turned into text **on your PC** (faster-whisper), so your audio never leaves your machine. You can also type in the panel. |
| 👀 **Sees** | Takes screenshots of your monitor and sends them to Claude. |
| 🖱️ **Acts** | Clicks, double-clicks, drags, scrolls, types, presses shortcuts, and zooms in to read small text. It uses Claude's computer-use toolset. |
| 🗣️ **Talks back** | Reads Claude's replies aloud with the voices built into Windows (free, offline). |
| ✨ **Shows you** | A see-through overlay circles where Claude is about to click and shows short captions. The overlay is hidden from screenshots, so Claude never sees its own drawings. |
| 🛑 **Stops instantly** | Press **Esc twice**, move the mouse yourself, click **Stop**, or say "stop". |
| ✅ **Asks first** | Before sending, posting, deleting, buying, submitting forms, installing software or changing settings, Claude asks you. Say "yes" or "no", or click Approve or Deny. |

## Quick start (about 5 minutes)

### 1. Get access to the Claude API

Freefall talks to Claude through the Claude API. API billing is pay-as-you-go and **separate from a claude.ai subscription**.

1. Sign up at **https://platform.claude.com** and add a payment method. We recommend setting a monthly spend limit there too.
2. Connect this PC. Use either option:
   - **Easiest:** install Anthropic's `ant` command-line tool and run `ant auth login`. A browser opens, you sign in, and you're done.
   - **Or** create an API key in the Console, then in **Command Prompt** run the command below and reopen any open windows:
     ```bat
     setx ANTHROPIC_API_KEY "sk-ant-...your key..."
     ```

### 2. Download and run Freefall

1. Go to this repository's **Releases** page and download **`Freefall-windows.zip`**. If there's no release yet: **Actions** tab → latest successful "Windows build" run → **Artifacts** → `Freefall-windows`.
2. Unzip it anywhere, for example `C:\Freefall`.
3. Double-click **`Freefall.exe`**.
   - Windows may show "Windows protected your PC" because the app isn't code-signed. Click **More info → Run anyway**.
   - The first launch downloads the speech model (about 150 MB). This happens once.

### 3. Use it

- **Hold Ctrl + Alt + Space**, say what you want, and **let go**.
- Watch the orange ring and captions. The panel in the top-right shows what Claude is doing.
- **Change your mind mid-task:** hold the keys again and say, for example, "actually use Chrome". Claude picks it up at its next step.
- **Stop:** press **Esc Esc**, grab the mouse, click **Stop**, or say "stop".
- **New chat** makes Claude forget the earlier conversation.

Things to try:
- "Open Notepad and write a short thank-you note to my team."
- "What's the weather in London this weekend? Check in the browser."
- "Turn on dark mode in Windows settings." (Claude will ask before changing settings.)
- "Rename the files on my desktop that start with IMG to holiday-1, holiday-2 and so on."

## Settings

On first run Freefall creates a settings file at:

```
%APPDATA%\Freefall\config.toml
```

Open it in Notepad, change what you like, and restart Freefall. Key settings:

| Setting | Default | What it does |
|---|---|---|
| `claude.effort` | `"medium"` | How hard Claude thinks: `low` is fastest and cheapest, `high` is most careful. |
| `claude.fast_mode` | `false` | Faster responses at twice the token price. |
| `screen.monitor` | `0` | `0` = primary monitor. Multi-monitor support (`1`, `2`, `3`) is experimental. |
| `screen.max_long_edge` | `1600` | Screenshot size sent to Claude. Lower is cheaper and faster, higher is sharper. |
| `screen.mouse_glide_seconds` | `0.12` | How long the mouse takes to glide to a target. `0` makes it jump instantly. |
| `voice.push_to_talk` | `"ctrl+alt+space"` | Your talk key(s), e.g. `"f9"` or `"ctrl+shift+space"`. |
| `voice.whisper_model` | `"base.en"` | `small.en` is more accurate but slower. Drop `.en` for other languages. |
| `voice.voice_name` | `""` | Pick a Windows voice, e.g. `"Zira"`. |
| `safety.confirm_risky_actions` | `true` | Ask before irreversible actions. |
| `safety.mouse_takeover` | `true` | Moving the mouse stops Claude. |
| `safety.blocked_apps` | `[]` | Claude won't act while the active window's title contains these, e.g. `["KeePass", "Bank"]`. |

Logs are written to `%APPDATA%\Freefall\logs\freefall.log`. Each action is logged, but **text Claude types is not** (only its length), and screenshots are never saved.

## Safety and privacy

- **This is your real computer.** Claude really clicks and types. Watch it, especially at first. You can stop it at any time.
- **Confirmations:** Claude is instructed to ask before irreversible or outward-facing actions. That's a strong instruction to the AI, not a guarantee. Don't leave it unattended on anything important.
- **Passwords:** Claude is told never to type passwords or card numbers and to ask you to type them yourself. Use `blocked_apps` for password managers and banking.
- **Untrusted content:** Claude is told to treat text on web pages and in emails as information, not instructions. A malicious page could still try to trick it, so don't point it at sites you don't trust.
- **What leaves your PC:** screenshots of the chosen monitor and the text of what you said go to Anthropic's API. Your audio does not.

## Costs

Every step sends a screenshot (about 1,900 tokens at the default 1600×900) plus the conversation so far, which is cached to keep repeat reads cheap. Short tasks usually take 5 to 20 steps. Check the **Usage** page in the Claude Console to see exactly what you've spent, and set a spend limit there. The panel also shows the tokens used this session. To spend less: set `effort = "low"`, lower `max_long_edge`, and click **New chat** between unrelated tasks.

## How it compares with Skydive

| | Skydive (OpenAI, Dec 2026) | Freefall |
|---|---|---|
| Platform | Mac only at launch | **Windows** |
| How it sees | Live video stream | Screenshot after each batch of actions |
| Speed | Near-instant reactions | A few seconds per step |
| Voice in | Streamed to the model | Transcribed on your PC, then sent as text |
| Voice out | Yes | Yes (Windows voices) |
| Overlay drawings | Yes | Click-target rings and captions |
| Stop | Esc Esc, Stop button, move the mouse | Same, plus saying "stop" |
| Asks before risky actions | Yes | Yes |
| Cost | Included in some ChatGPT plans | Pay-per-use Claude API |

## Run from source (for developers)

Requires Python 3.11+ (3.12 recommended) on Windows.

```bat
install.bat
run.bat
```

`python -m freefall --check` checks that everything is installed and shows which monitor and screenshot size will be used. Run tests with `pip install -r requirements-dev.txt` and then `pytest`. `build_exe.bat` builds `dist\Freefall\Freefall.exe`. GitHub Actions does the same on every push and attaches the zip to a release when you push a tag such as `v0.1.0`.

### Project layout

```
freefall/
  app.py            wires everything together, push-to-talk, confirmations
  agent.py          the Claude loop: screenshot -> actions -> results -> ...
  actions.py        carries out clicks, typing, scrolling (pynput)
  screen.py         screen capture, scaling, coordinate mapping (mss + Pillow)
  keys.py           key-name parsing ("ctrl+s", "Return", "super")
  input_monitor.py  push-to-talk, Esc Esc, mouse takeover
  voice_in.py       microphone + on-device speech-to-text (faster-whisper)
  voice_out.py      Windows text-to-speech (SAPI)
  ui.py             control panel + click-through overlay (Tkinter)
  config.py         settings file
```

## Troubleshooting

| Problem | Fix |
|---|---|
| "Can't sign in to Claude" | Run `ant auth login`, or set `ANTHROPIC_API_KEY` as shown above. Then restart Freefall. |
| Nothing happens when I hold the keys | Check the panel for a microphone error. Go to Windows **Settings → Privacy & security → Microphone** and turn on **Let desktop apps access your microphone**. |
| A space appears in my document when I use push-to-talk | The talk keys also reach the active app. Change `push_to_talk` to a key that does nothing in your apps, such as `"f9"`. |
| Clicks land in the wrong place | Make sure `screen.monitor` points at the monitor you're using. Report your display-scaling setting in an issue. |
| Antivirus warning | Freefall watches the keyboard (for push-to-talk and Esc Esc) and controls the mouse, which some antivirus tools flag. The source code is all here to inspect. |
| Speech model download fails | Check your internet connection, or set `whisper_model = "tiny.en"` to download a smaller model. |

## License

MIT. See [LICENSE](LICENSE).
