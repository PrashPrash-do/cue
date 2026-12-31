# Cue — a local voice agent for your computer

Cue is a voice-first computer-use agent that runs on your own computer. You speak or type a task. Cue looks at the screen, chooses one step at a time, carries it out, and checks the screen again. It asks before risky steps, and you can stop it at any time.

It has two ways to work:

- **Demo sandbox** — a safe practice desktop drawn in the browser. No model, account, or API key is needed.
- **Real computer** — Cue sees your screen and moves the mouse or types. It uses a local model through Ollama or any OpenAI-compatible cloud model that accepts images.

Cue was built after studying OpenAI's **Skydive** and the open-source agents that followed it. The research, sources, and trade-offs are in [docs/RESEARCH.md](docs/RESEARCH.md).

---

## Quick start

### 1. Start Cue

**macOS or Linux**

```bash
./start.sh
```

**Windows**

Double-click `start.bat`, or run `start.bat` in Command Prompt.

The launcher creates a local Python environment in `.venv`, installs the packages, starts the server, and opens `http://127.0.0.1:3000` in your default browser. The first start takes a minute. Keep the terminal open while you use Cue. Press `Ctrl+C` there to quit.

You need **Python 3.10 or newer** and a modern browser: Chrome, Edge, or Safari. Voice input works best in Chrome or Edge.

If the launcher says it could not install the desktop packages, the app still starts in demo mode. See [Linux setup](#linux-setup).

### 2. Try the demo (no setup)

In the browser, choose **Demo sandbox** if it is not already selected. Then try:

- Click **Grocery note**, or say/type “Write a note with my grocery list”.
- Click **48 × 7 in Calculator**.
- Click **Where is the theme setting?** to see **Show me** mode. Cue points at the right control and explains it. It does not click.
- Type “Delete the Weekend ideas note”. Cue pauses and asks for your OK before deleting. Try **Deny**, then run it again and choose **Approve step**.

Use the **mic** button to speak a command. Click it again or press Esc to cancel listening. Use the **Voice replies on** button in the top bar to turn spoken answers on or off. The **Stop** button, Esc, or the Stop control on the stage ends a running task.

> Cue does not listen all the time and has no wake word. Click the mic (or type) for each task.

### 3. Connect a model for real tasks

Open **Settings** (click the status pill at the top, or the provider card at the bottom of the left rail). Choose one option, click **Test connection**, then **Save changes**.

#### Option A — Ollama (runs on your computer)

1. Install Ollama from [ollama.com](https://ollama.com), then open the Ollama app (or run `ollama serve`).
2. Download a model that can see images and call tools:

   ```bash
   ollama pull qwen3-vl:8b
   ```

   This is about 6 GB and is a good fit for a machine with roughly 16 GB of memory. On 8 GB, try the smaller `qwen3-vl:4b`. Small models make more mistakes; keep tasks short and watch the screen.
3. In Cue's settings, choose **Ollama**, keep the address `http://localhost:11434`, and set the vision model name to the one you pulled.
4. Click **Test connection**, then **Save changes**.

Your screen images and task text stay on your computer in this mode.

#### Option B — Cloud model (OpenAI-compatible)

1. In Cue's settings, choose **Cloud model**.
2. Enter a server address, model name, and API key. The default address is `https://api.openai.com/v1`. Use the exact model name your provider supports for image input. For OpenAI, `gpt-4.1-mini` is a vision-capable starting point; check your provider's current model list.
3. Click **Test connection**, then **Save changes**.

The server must accept an OpenAI-style `POST /chat/completions` request with an image in the message. HTTPS is required for non-local servers. `http://` is allowed only for `localhost`, `127.0.0.1`, and `::1`.

In cloud mode, each screenshot step and your task text go to the provider you choose. See [Privacy and data](#privacy-and-data).

You can also set the key with an environment variable instead of saving it in Cue: `CUE_API_KEY` (any cloud provider), `OPENAI_API_KEY` (only for `api.openai.com`), or `OPENROUTER_API_KEY` (only for `openrouter.ai`). Environment variables take priority over the saved key.

### 4. Run your first real task

Start with something small and harmless, such as “Open the calculator and calculate 48 times 7” or “Open a new note and type today's date”. Keep the Cue browser window visible and watch what happens. Press Esc if anything looks wrong.

Cue takes one screenshot per step and runs at most **20 steps** per task. It works best when the target window is clearly visible and the task is specific.

---

## Platform setup

### macOS

Give permission to the app that launches Cue (Terminal, iTerm, or your Python launcher), not to the browser tab:

1. **System Settings → Privacy & Security → Screen Recording** (on newer macOS: **Screen & System Audio Recording**). Turn on your terminal app.
2. **System Settings → Privacy & Security → Accessibility**. Turn on your terminal app.
3. Quit and reopen the terminal, then start Cue again.

Allow microphone access for the browser when it asks, or voice input will not work.

### Windows

Cue runs on 64-bit Windows 10 (version 2004 or later) and Windows 11.

- Install Python 3.10+ from [python.org](https://www.python.org/downloads/) and tick **Add python.exe to PATH**.
- Double-click `start.bat`. If Windows Firewall asks, click **Allow access**. Cue listens only on this computer.
- Allow microphone access for the browser if you use voice.
- `start.bat` installs the desktop packages automatically. If Windows shows a SmartScreen prompt for Python packages, only continue if you trust the source.
- If Cue stops with an error, the window stays open so you can read the message.

### Linux setup

Cue supports an **X11** desktop session. Wayland limits screen capture and synthetic input; log out and choose an **X11/Xorg** session on the login screen if needed.

On Debian or Ubuntu, install the system packages before starting Cue:

```bash
sudo apt update
sudo apt install python3 python3-venv python3-tk python3-dev python3-xlib scrot xclip
```

Then run `./start.sh` from a terminal inside the desktop session. If screen capture or typing fails, confirm that `DISPLAY` is set (`echo $DISPLAY` should print something like `:0`).

---

## What Cue can do

Cue asks a vision model for one strict JSON action per step. Supported actions:

| Action | What it does |
| --- | --- |
| `click`, `double_click`, `right_click`, `move` | Move or click at a screen position |
| `drag` | Drag from one point to another |
| `type` | Type text |
| `key`, `hotkey` | Press one key or a keyboard shortcut |
| `scroll` | Scroll at a position |
| `wait` | Wait briefly |
| `open_app`, `open_url` | Launch an app or open a web page |
| `done` | Say the task is finished, with a summary |
| `ask` | Stop and ask you for information |
| `point` (Show me mode) | Point at a control and explain it, without clicking |

There are two modes:

- **Act** — Cue carries out the task.
- **Show me** — Cue points at the next control and explains the step. It never clicks or types in this mode.

---

## Safety

Cue is an assistant, not a guarantee. A model can misread the screen, click the wrong thing, or be tricked by text on a page.

- **Safety pauses** are chosen in Settings:
  - **Risky steps only** (default) — pauses before steps that send, delete, pay, publish, install, open a terminal, or handle secrets.
  - **Every step** — pauses before each action.
  - **Auto-run** — runs actions without routine pauses. Typing secret-like text still pauses.
- **Approval cards** show what Cue plans to do. **Deny** stops the task before that step runs.
- **Stop controls**: the red Stop button in the top bar or stage, or press **Esc**.
- **Mouse fail-safe**: in real mode, PyAutoGUI's fail-safe is on. Move the mouse quickly to a screen corner to abort input.
- **Demo mode** never touches your real mouse, keyboard, clipboard, apps, or files.

Do not leave Cue unattended on tasks that involve money, accounts, private data, or destructive changes. Test on a spare window or folder first.

---

## Privacy and data

- **Settings** are kept in `~/.cue/config.json` (override the folder with `CUE_HOME`). On macOS and Linux this file is set to owner-only permissions. An API key entered in the app is stored there as plain text; on a shared computer, prefer an environment variable.
- **API key handling** — the saved key is never sent back to the browser. `Test connection` and model calls use it on the server side.
- **Screenshots** are captured in memory, sent to the model provider you chose, and forwarded to your browser for the stage preview. Cue does not write screenshots to disk.
- **What leaves your computer** — with **Ollama**, screen images and prompts stay on your machine. With **Cloud model**, they go to the server address you entered. In **Demo**, no model calls are made and your real screen is not captured.
- **Voice input** uses your browser's speech recognition. Chrome and Edge usually send audio to their speech service; Safari uses Apple's service. Cue does not receive or store raw audio.
- **Voice replies** use your browser/system speech synthesizer. Depending on your OS and voices, this can be on-device or online.
- **Local files** — the page loads its fonts, scripts, and styles from Cue itself, with no external font or analytics requests. Recent task titles are kept in your browser's `localStorage`, not on the server. Demo notes are reset when the server restarts.
- **No telemetry** is collected by Cue.

Delete `~/.cue/config.json` to remove saved settings. To remove Cue completely, delete this folder and `~/.cue`; keep or delete `.venv` as you like.

---

## Optional: `.env` file

Copy `.env.example` to `.env` to change defaults. Real environment variables win over values in `.env`. Cue reads `.env` at startup.

Useful variables: `CUE_PROVIDER` (`demo`, `ollama`, or `openai`), `CUE_MODEL`, `CUE_BASE_URL`, `CUE_API_KEY`, `CUE_SAFETY` (`risky`, `every`, or `auto`), `CUE_CUSTOM_INSTRUCTION`, `CUE_HOST`, `CUE_PORT`, `CUE_HOME`, `CUE_NO_BROWSER=1`.

By default Cue listens only on `127.0.0.1` (this computer). Do not change `CUE_HOST` to `0.0.0.0` unless you understand the risk: the server has no login screen.

---

## Tests

The repository includes 30 unit tests for safety rules, the action parser, demo flows, the agent loop, config/key handling, and provider request formats against a local mock server.

```bash
# macOS or Linux
.venv/bin/python -m unittest discover -s tests -v

# Windows
.venv\Scripts\python -m unittest discover -s tests -v
```

What the automated tests cover:

- Demo flows: grocery note, calculator, Show me, delete with approve or deny, unknown task.
- Safety classification and approval decisions, including secret typing in auto-run.
- Strict JSON parsing and action validation.
- Config validation and private key handling.
- Ollama and OpenAI-compatible request payloads, image encoding, unsupported-parameter retry, auth errors, and key redaction.

What they do **not** cover:

- Real mouse, keyboard, clipboard, and app launching on a live desktop.
- A real Ollama or cloud model's visual accuracy.
- Real microphone speech recognition. The browser voice wiring was checked with a simulated speech engine, not with a physical microphone.

The app was built and checked in a headless Linux workspace. Real desktop control could not be run there. Treat the first run on your own computer as a test: keep the window visible and use a harmless task.

---

## Troubleshooting

**“Voice input is not supported in this browser.”**  
Use Chrome, Edge, or Safari. Check that the page is on `http://127.0.0.1:3000` or `http://localhost:3000`, not an insecure remote address. In Chrome/Edge, microphone access also needs a network connection for speech recognition.

**“Ollama is not running on this computer.”**  
Open the Ollama app or run `ollama serve`, then click **Test connection** again.

**“model is not installed”**  
Run `ollama pull <model-name>` with the exact name shown in Settings, then test again.

**“The provider rejected the API key.”**  
Paste the key again, or remove it from Settings and set `CUE_API_KEY`. Do not paste keys into chats or commit them to files.

**The cloud model returns an error about images or parameters.**  
The model may not accept image input, or it may reject a parameter. Cue already retries without `temperature` and JSON mode when a server says they are unsupported. Try a vision-capable model.

**Cue clicks or types in the wrong place (real mode).**  
Stop with Esc. Use a larger, clearer window; make the task more specific; or try a stronger model. Screenshots are taken before each step, so a moving screen can confuse a small model.

**Screen capture is black or permission is denied on macOS.**  
Remove your terminal app from the Screen Recording list, add it again, and restart the terminal and Cue.

**Linux: desktop control fails.**  
Use an X11 session and install the packages listed in [Linux setup](#linux-setup). Run Cue from a terminal inside the desktop session.

**Port 3000 is already in use.**  
Start with another port: `./start.sh --port 3001` (or `python -m cue --port 3001`), then open `http://127.0.0.1:3001`.

**Fonts or icons look wrong.**  
Hard-refresh the page once (`Ctrl+Shift+R` or `Cmd+Shift+R`) so the browser loads the bundled local fonts.

---

## Project layout

```text
cue/
  __main__.py      Launcher and .env reader
  agent.py         Screenshot → model → safety → act loop
  config.py        Local settings and key handling
  demo.py          Scripted practice desktop tasks
  desktop.py       Real screen capture and input control
  parser.py        Strict action parsing and validation
  prompts.py       System and user prompts for the model
  providers.py     Ollama and OpenAI-compatible clients
  safety.py        Risk rules and approval decisions
  server.py        FastAPI server and WebSocket task runner
  static/          Browser UI, styles, scripts, local fonts
tests/             Unit tests (30)
docs/RESEARCH.md   Skydive and open-source research notes
start.sh           macOS/Linux launcher
start.bat          Windows launcher
requirements*.txt  Python packages
.env.example       Optional environment settings
```

---

## Research and alternatives

Skydive is OpenAI's fast voice-controlled desktop agent, launched for macOS on December 14, 2026 and for Windows on December 18, 2026. It streams live screen video and voice to GPT-6.1 Terra, uses real-time safety monitors, and needs a paid ChatGPT plan. Full details, sources, and the open-source alternatives I reviewed are in [docs/RESEARCH.md](docs/RESEARCH.md).

Cue is an independent project. It is not affiliated with OpenAI or with any of the open-source projects named in the research notes.

If you want a packaged overlay app with **always-listening local speech**, try one of those projects as well and compare it on your own computer:

- **EschatiaLabs/localdive** — fully local voice, pointing, and decision models, two modes, Apache-2.0.
- **ThinkFlowLab/openSkydive** — Tauri desktop agent with local or cloud models, MCP server, Apache-2.0.
- **Valen-Team/open-skydive** — Electron floating bar with bundled offline speech and click approval, Apache-2.0.

Cue is deliberately smaller: one Python server, one browser page, easy to read and change, with a built-in safe demo and a clear approval gate.
