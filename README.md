# LAL v2

A local assistant for this computer: it answers questions from sources and operates software. Everything runs here; nothing is sent out unless you allow internet for a session.

## Use it

    ./lal2 sky                                   open the Sky window
    ./lal2 sky "Make a red chair in Blender"     one task from the terminal
    ./lal2 sky --file sales.csv "Chart revenue per product from sales.csv"
    ./lal2 ask "How does a rain gauge measure rainfall?"
    ./lal2 ask --online "What is the newest Blender version?"
    ./lal2 research --sources "rain gauge"       search only; needs no model

Sky works in `~/LAL-Sky`. Results are saved there. Each run keeps a record and a copy of the earlier files in `~/.local/state/lal2/sky/runs`; to undo a run, copy its `before` folder back (not kept when the work folder is over 300 MB; Sky says so).

Simple direct requests need no model and are done at once: `google best tomato varieties` (opens the results in your own browser; from the laptop or with `--here`), `open calculator`, `press ctrl+s`, `click "Save"`, `scroll down`, `stop` (also in Spanish: `abre …`, `pulsa …`, `para`).

| Option | Meaning |
|---|---|
| (none) | Sky uses its own hidden desktop. It cannot see your files, and applications have no internet. You can keep working. Flatpak, Steam and home-folder programs cannot run there; use `--here` for those. |
| `--watch` | Shows that separate desktop in a window. |
| `--here` | Sky uses your real desktop and your real applications. It asks before sensitive actions, pauses when you touch the mouse or keyboard, and stops on Escape. |
| `--online` | Allows internet for this session, both for research and inside applications. |

## Talk to it

In the Sky window, hold **Hold to talk** (or F9), speak, and let go. The words appear in the task field; correct them if needed and press Enter. “Stop” acts at once. Permission is never given by voice. The microphone is open only while you hold the button, no sound is saved, and the recogniser has no internet access. Install once with `./restore-voice`.

English works well for whole sentences. Spanish is weak, above all for short commands: read what it heard.

## From a Windows laptop

Sky then works on the **laptop's** screen, programs and one shared folder, while this computer does the thinking. Both must be in the same Tailscale network. In PowerShell on the laptop, once:

    mkdir "$HOME\sky" -Force
    scp "gron@main-pc:Desktop/LAL-v2/clients/windows/*" "$HOME\sky"   # also updates an older copy
    & "$HOME\sky\sky.cmd" -Check   # tests the laptop alone, in Notepad
    & "$HOME\sky\sky.cmd" -Server gron@main-pc   # connects, remembers the computer and opens the panel
    & "$HOME\sky\sky.cmd" -Shortcut   # puts Sky on the desktop

`./clients/make-installer NAME@COMPUTER Sky.cmd` packs the Windows part into one file to double-click; run a newer one to update.

The panel stays above other windows; drag it anywhere. Click the microphone once (or press Ctrl+Alt+Space), then just talk: it keeps listening until you click it again. A pause ends a sentence, and the task starts after three seconds; keep talking to add to it, say “cancel”, or click the text to correct it. Answers to Sky's questions are sent the same way. What you say while Sky works is kept and offered afterwards, never started by itself. While the microphone is open, sentences from anyone in the room or from a video count too; silence never leaves the laptop, and speech is neither saved nor logged unless it becomes a task or an answer. **Pause** and **Cancel task** work at once, even in the middle of typing; saying “pause”, “continue” or “stop” works too. A script already calculating on this computer finishes its calculation during a pause.

Sky has its own blue pointer and never uses your mouse: it presses controls through the accessibility interface, or sends the click straight to the program. Some programs ignore such clicks, mostly games and drawing areas; Sky then reports that nothing changed. There is only one keyboard, so Sky waits while you click or type.

`sky.cmd "TASK"` does one task without the panel, `-Text` asks for tasks in the terminal, `-Online` allows internet for scripts and research on this computer.

- It asks before sensitive actions, pauses while you click or type, and stops on Escape.
- Only `LAL-Sky` in your Windows user folder is shared. Scripts such as Blender or spreadsheet work run here, on a copy of that folder, and results are copied back.
- The connection is SSH: no new port is opened. It asks for this computer's password each time.
- Programs started as administrator cannot be operated.

## How it works

    task → plan → look → one action → check it is still valid → do it → measure what changed → … → independent check → result

- **Look** (`src/sky/screen.py`): reads the controls of the active window through the accessibility interface, plus a screenshot for programs that expose none.
- **Reflexes** (`src/sky/reflex.py`): requests that plain code understands completely skip the model.
- **Act** (`src/sky/agent.py`): mouse, keyboard and applications, or a script when a program has a scripting interface.
- **Research** (`src/sky/research.py`): a claim is kept only if its quotation is really in the source and its numbers match.
- **Isolation** (`src/sky/sandbox.py`, `src/sky/display.py`): scripts never have access to personal files, in any mode, and have internet only with `--online`. Even then the kernel (Landlock) blocks your screen and local services other than web ports 80 and 443. What a failed script changed is undone before the next attempt.

## Teach it another program

Every installed graphical program works through the screen with no setup. If a program can also be scripted, add one file to `apps/`. No code change is needed. The smallest one is `apps/python.json`; `apps/blender.json` shows most options:

| Field | Purpose |
|---|---|
| `name`, `for`, `language` | What Sky reads to decide when to use it |
| `run` | The command; `{script}` is the generated script, `{document?}` the existing document |
| `notes`, `example`, `design` | What the script writer must know |
| `document`, `preview`, `wrapper` | Kept document, picture to inspect, code around the script |
| `describe`, `programs`, `timeout` | Script that lists an existing document, further commands this channel replaces, time limit in seconds |
| `review`, `hints` | Output lines that mean "improve this", and advice for known errors |

## Models

Uses Ollama on this machine. Defaults, chosen by measurement: `qwen3-vl:4b-instruct` looks and decides, `gemma4:e4b` writes new designs and difficult scripts. To change them, create `~/.config/lal2/sky.json`:

    {"model": "NAME", "writer": "NAME", "searxng": "http://127.0.0.1:8888"}

All fields are optional. `searxng` is your own search server, if you run one; without it, online search uses Marginalia and Wikipedia.

## Prepare and test

    ./restore-desktop                 once, while online: fetches the hidden desktop's programs
    python3 test/sky_test.py          isolation, input and evidence checks; no model needed
    npm test && npm run typecheck     library checks

`RECOVERY.txt` covers the offline library. `LAL-recovery-plan.md` and `SKYDIVE-RESEARCH.md` hold the plan and the design research.
