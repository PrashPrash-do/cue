# Research notes: Skydive and local computer-use voice agents

**Research date:** December 30, 2026  
**Purpose:** Decide what to build for a local, voice-first agent that runs on the user's own computer.

---

## 1. What OpenAI Skydive is

Skydive is a voice-controlled computer-use mode in the ChatGPT desktop app. You talk to your computer, and Skydive looks at the screen and controls the mouse and keyboard for you.

| Item | Finding |
| --- | --- |
| Launched | macOS on December 14, 2026; Windows on December 18, 2026 |
| Systems | macOS 26 or later; Windows 10 version 2004 (build 19041) or later, including Windows 11 |
| Model | GPT-6.1 Terra |
| Input | Voice streamed as audio tokens, plus live screen video |
| Access at launch | Pro 100, Pro 200, Pro 500 outside the EEA, UK, and Switzerland; Business Premium seats in supported regions |
| Holiday trial | Plus and Business Standard: one free hour per week until January 2, 2027 |
| Weekly use if the whole allowance went to Skydive | Pro 100: 5 h; Pro 200: 10 h; Pro 500: 25 h at Default speed or 2.7 h at Fastest; Business Premium: 5 h |
| Usage rules | Shares included usage with ChatGPT Work and Codex; background listening counts even when silent; limits can be exceeded using credits |
| Speed claims | OpenAI says Skydive is much faster than earlier screenshot loops; coverage reports roughly 2 minutes versus 11 minutes on OSWorld 2.1 |

**How it differs from earlier computer-use loops.** Instead of taking one screenshot, sending it to a model, and asking for another, Skydive sends a continuous video feed of the desktop and streams voice audio directly to the model. OpenAI also says mouse speed can be adjusted.

**Safety.** OpenAI describes real-time, two-step safeguards that monitor both responses and actions and can intervene before a flagged action runs. Skydive can pause before some actions, such as sending messages. The user can stop a task with **Stop** or by pressing **Esc** twice, and can mute listening with the microphone control. The company warns that no safeguard is a substitute for watching what the agent does.

**Privacy.** OpenAI says images, video, and audio from the Skydive app are not stored or retained, and Skydive app data is not used for training. It may keep a transcript, a text summary of the screen, or a record of actions if safeguards flag a potentially unsafe action. Independent reviewers still recommend treating a screen-controlling agent as sensitive: it can see whatever is open on the desktop.

**Takeaway.** Skydive's key ideas are (1) low-friction voice input, (2) continuous awareness of the screen, (3) real-time safety checks, (4) obvious stop controls, and (5) clear status while it acts. It is a closed, cloud-only product tied to paid ChatGPT plans. That leaves room for a local tool.

Sources: [1]–[9].

---

## 2. Open-source alternatives reviewed

The launch produced several open-source projects within days. These notes come from their READMEs, releases, and project pages around December 30, 2026. They are fast-moving projects; verify current capabilities before installing one.

### EschatiaLabs/localdive

- **License:** Apache-2.0.
- **What it is:** A fully local, resident voice assistant. It stays in the background and keeps listening, with a floating bar and overlay. It lets you interrupt or correct a task mid-run.
- **Local stack:** Local speech recognition (Moonshine), local speech output (Kokoro, Piper, or VoxCPM), a pointing model (Deixis), a decision model, and an optional language model. It can use the OS accessibility tree before falling back to visual pointing.
- **Modes:** **Do** (carries out tasks) and **Show me** (points and explains without clicking). Also runs as an MCP server.
- **Models:** Runs through Ollama with profiles from "tiny" (8 GB RAM) to "max" (24 GB GPU or 32 GB Apple Silicon). Works offline after setup and downloads.
- **Platforms:** macOS, Windows, and Linux. Linux needs X11; Wayland has limits.
- **Privacy:** No accounts, telemetry, or tracking, per its project site.
- **Caveats:** You need enough memory for local models. A local decision model can be less accurate than a frontier model. Permission boundaries on Windows and macOS still apply.
- **Install options mentioned:** npm / `npx localdive`, Homebrew, Scoop, or from source.

Sources: [10]–[13].

### ThinkFlowLab/openSkydive

- **License:** Apache-2.0.
- **What it is:** A free desktop agent (alpha) with an overlay bar. You speak, type, or invoke it through MCP; an agent clicks and types through apps. It is built with Tauri 2, Rust, and a Python bridge on the openJiuwen framework.
- **Models:** Supports any model that accepts images and calls tools, including cloud providers and local models through Ollama or LM Studio.
- **Modes:** Act, Background, Dry run, and Guide. An MCP server is available and off by default.
- **Platforms:** macOS 14 or later, Windows x64, Linux x64 on X11. Installers are not yet signed on macOS and Windows; Linux requires system Python 3.11–3.14.
- **Local models:** The project tested Qwen3.5 9B with Ollama on a Mac Studio (36 GB). It says small local models can misclick or leave forms unfinished, so it recommends short tasks and watching the screen.
- **Caveats:** Alpha software. Its privacy docs say text typed by the agent is kept in plain text, so users should treat logs as sensitive. The default configuration can send messages without asking again; the Safe mode adds confirmations.

Sources: [14]–[18].

### Valen-Team/open-skydive

- **License:** Apache-2.0.
- **What it is:** A cross-platform Electron desktop agent built around a compact floating "Spotlight" bar, with a visible blue pointer and inline approvals. Version 0.7.0 was released December 30, 2026.
- **Local features:** Offline streaming Mandarin/English speech is bundled in the installers; optional larger speech packs support more languages. It also has local OCR, app launching, and common shortcuts.
- **Models:** Connects to multiple cloud providers and local endpoints for open-ended visual tasks. Optional cloud live-voice modes exist.
- **Safety:** Three modes on the bar — Auto-run, Confirm Each Step, and Guide Only — plus a hard approval floor for payments, deletions, publishing, permissions, terminal commands, and sensitive inputs. Double Esc hides it; no background capture while hidden.
- **Platforms:** macOS, Windows, Linux. The release notes describe Apple silicon DMG/PKG builds as Developer ID signed and Apple notarized.
- **Caveats:** Many features and provider integrations make it larger than Cue. Earlier versions had a different mode set; check the v0.7.0 notes before relying on older descriptions. Its standalone MCP tools can capture the whole screen and may call a hosted service unless configured otherwise.

Sources: [19]–[22].

---

## 3. What was built here: Cue

Instead of wrapping one of those projects, I built a small application called **Cue** in this workspace. It takes the ideas above and keeps the implementation inspectable.

### Design choices

| Choice | Reason |
| --- | --- |
| Python FastAPI server + one browser page | Runs on Windows, macOS, and Linux with only Python and a browser. No native installer or build chain. |
| Browser Web Speech API for input and speech synthesis for output | Voice works without bundling speech models. Easy to replace later. |
| Demo sandbox as the default provider | A new user can try the full loop safely, with no model, key, or screen permission. |
| Local Ollama or any OpenAI-compatible cloud model | The user chooses the privacy/quality trade-off instead of being locked to one vendor. |
| One screenshot and one strict JSON action per step | Simple to audit, simple to constrain, and tolerant of model differences. |
| No accessibility-tree integration yet | Keeps the first version small. Coordinates come from the model's view of the screenshot. |
| Separate `show` mode | Matches Skydive-style guidance: point and explain without taking control. |
| Approval gate and secret detection in code, not only in the prompt | Safety does not depend on the model following instructions. |

### How the loop works

1. Capture the primary screen (or the practice desktop in Demo) and resize the screenshot for the model.
2. Send the task, mode, safety policy, recent history, and screenshot to the chosen provider.
3. Extract one JSON action. Reject unknown actions and invalid values.
4. Classify the step as safe or risky. In **Show me**, turn actions into a pointer-only explanation.
5. If policy requires it, pause and show an approval card. Deny ends the task before the action runs.
6. Execute the action, show a caption and a step card, then repeat.
7. Stop on `done`, `ask`, a denial, the step limit (20), an error, or the user's Stop/Esc.

### Comparison at a glance

Data for non-Cue products comes from their own documentation; none of them were installed or benchmarked in this workspace.

| | OpenAI Skydive | localdive | openSkydive | Valen open-skydive | Cue |
| --- | --- | --- | --- | --- | --- |
| License | Closed | Apache-2.0 | Apache-2.0 | Apache-2.0 | Local project |
| Voice input | Streamed audio to GPT-6.1 Terra | Local, always-listening | Voice or text; local model optional | Bundled offline speech + optional cloud voice | Browser Web Speech, click-to-talk |
| Model | OpenAI only | Local decision/pointing models | Any vision + tool model; local Ollama/LM Studio | Multiple cloud providers and local endpoints | Ollama or OpenAI-compatible cloud |
| Screen input | Live video | Screen sampling plus accessibility tree | Screenshots/stream plus accessibility text | Screen plus OCR | One screenshot per step |
| Always listening | Yes; counts toward usage even in silence | Yes | Push-to-talk / shortcut | Push-to-talk or bar | No; click the mic per command |
| Safety controls | Real-time monitors, pauses, Stop/double Esc | Confirmation prompts and modes | Modes including Guide; Safe mode adds confirmations | Three modes plus hard approval floor | Policy gate, approval cards, Stop/Esc, secret detection |
| Runs offline | No | Yes, after model download | With local model; more setup | Common actions and speech offline; open-ended visual tasks may need a model | Demo offline; real mode offline with Ollama; speech may need network |
| Native overlay | Yes | Yes | Yes | Yes | No, browser workspace |

### Honest limits of Cue

- **It is not Skydive-fast.** It takes a fresh screenshot per step and waits for a full model reply. That is slower and less smooth than live video, and it can miss hover menus or animations.
- **It does not bundle local speech.** Browser speech recognition may send audio to Google or Apple. For a fully offline voice stack, localdive or Valen's bundled speech pack is a better starting point.
- **No accessibility tree.** Cue relies only on pixels. Local models can misread small controls. Models need image input.
- **Cloud mode is not private from the provider.** Each step sends a screenshot and task text to the chosen server.
- **Real desktop control is unverified in this workspace.** The workspace is headless Linux, so tests cover demo flows, safety, parsing, and provider request formats, not a live mouse and keyboard. The user must test on their own computer.
- **The step limit is fixed at 20.** Long workflows need a task split into smaller commands.
- **The approval check is rule-based.** It catches many risky words and actions, but not every possible harmful step. Auto-run should be used with care.

---

## 4. Recommendation

- **Default for this project:** use Cue with **Demo sandbox** to try the experience, then connect **Ollama** for private real tasks, or a vision-capable cloud model for better accuracy.
- **If a native, always-listening, fully local assistant is the priority:** evaluate **localdive** on the target computer and compare accuracy on real tasks.
- **If a packaged Tauri overlay with MCP or a polished installer is preferred:** evaluate **openSkydive**.
- **If bundled offline speech and a floating bar matter more than a small codebase:** evaluate **Valen-Team/open-skydive**.

No agent should be given unattended access to payments, email sending, account settings, or destructive file operations without review.

---

## 5. Sources

All links accessed December 30, 2026.

**OpenAI Skydive**

1. OpenAI, "Meet Skydive," December 14, 2026. <https://openai.com/index/meet-skydive/>
2. OpenAI Help Center, "Using Skydive on Mac and Windows." <https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows>
3. OpenAI Help Center, "Skydive holiday promo." <https://help.openai.com/en/articles/20001753-skydive-holiday-promo>
4. ChatGPT Learn, "Skydive." <https://learn.chatgpt.com/docs/features/skydive>
5. OpenAI Deployment Safety Hub, "Addendum to GPT-6 Astra System Card: GPT-6.1 Terra — Skydive." <https://deploymentsafety.openai.com/gpt-6-1-terra/skydive>
6. The Verge, "OpenAI claims ChatGPT will use your computer faster than you can with Skydive," December 14, 2026. <https://www.theverge.com/ai-artificial-intelligence/1055846/openai-skydive-chatgpt-computer-use>
7. The Verge, "ChatGPT's Skydive voice control is now on Windows," December 18, 2026. <https://www.theverge.com/ai-artificial-intelligence/1059712/openai-chatgpt-skydive-windows-voice-control>
8. TechCrunch, "OpenAI's Skydive offers high-speed voice-controlled computer use," December 14, 2026. <https://techcrunch.com/2026/12/14/openais-skydive-offers-high-speed-voice-controlled-computer-use>
9. Bloomberg, "OpenAI's Skydive Will Let Users Control Computers by Voice at Human Speed," December 14, 2026. <https://www.bloomberg.com/news/articles/2026-12-14/openai-s-skydive-will-let-users-control-computers-by-voice-at-human-speed>

**localdive**

10. GitHub, EschatiaLabs/localdive. <https://github.com/EschatiaLabs/localdive>
11. localdive project site. <https://localdive.info/>
12. Eschatia Labs, "localdive: local audio computer use." <https://eschatialabs.com/projects/localdive>
13. Eschatia Labs, "localdive stays ready in the background," December 15, 2026. <https://eschatialabs.com/blog/localdive-stays-ready>

**openSkydive**

14. GitHub, ThinkFlowLab/openSkydive. <https://github.com/ThinkFlowLab/openSkydive>
15. openSkydive project site. <https://thinkflowlab.ai/openskydive>
16. openSkydive, "Models" documentation. <https://github.com/ThinkFlowLab/openSkydive/blob/main/docs/models.md>
17. openSkydive, "Install" documentation. <https://github.com/ThinkFlowLab/openSkydive/blob/main/docs/install.md>
18. GitHub, ThinkFlowLab/openSkydive releases. <https://github.com/ThinkFlowLab/openSkydive/releases>

**Valen-Team/open-skydive**

19. GitHub, Valen-Team/open-skydive. <https://github.com/Valen-Team/open-skydive>
20. Open Skydive project site. <https://valen-team.github.io/open-skydive>
21. GitHub, "Release Open Skydive 0.7.0," December 30, 2026. <https://github.com/Valen-Team/open-skydive/releases/tag/v0.7.0>
22. Open Skydive, "Getting started" documentation. <https://github.com/Valen-Team/open-skydive/blob/main/docs/getting-started.md>

**Possibly relevant, not evaluated in depth**

23. ByteDance UI-TARS Desktop — an earlier open-source computer-use agent stack. <https://github.com/bytedance/UI-TARS-desktop>

---

## 6. Research caveats

- Skydive's plan availability, limits, and system requirements can change. Check the official Help Center before purchasing.
- OpenAI's privacy statements describe OpenAI's own handling. A screen agent still exposes whatever is on screen to the model provider during a task.
- The open-source projects above launched within days of each other and are changing quickly. Version numbers and features may differ by the time you read this.
- Performance claims from vendors were not reproduced here. Cue's tests cover this project's own code, not the quality of any model.
- Cue is an independent project and is not affiliated with OpenAI, Eschatia Labs, ThinkFlowLab, or Valen Team.
