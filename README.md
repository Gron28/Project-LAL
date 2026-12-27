# LAL

LAL runs language models on your own computer. You find one, see whether it fits before you download it, talk to it, and test it with questions of your own. **Air** is inside: it talks with you like on the telephone and works on your screen.

It is free, for Windows and Linux, and needs nothing but Python and [Ollama](https://ollama.com). Conversations, tests and settings stay on your computer.

![The models, measured against the memory of this computer](docs/lal/models.png)

<sub>Sizes and memory are real, speeds and test results are examples.</sub>

## Install

LAL needs Python 3.11 or newer. On Windows, `install.cmd` offers to get it when it is missing; it is also on [python.org](https://www.python.org/downloads/).

| | |
|---|---|
| Windows | [Download it](https://github.com/Gron28/Project-LAL/archive/refs/heads/main.zip), unpack it, and double-click `install.cmd` |
| Linux | [Download it](https://github.com/Gron28/Project-LAL/archive/refs/heads/main.zip), unpack it, and run `sh install.sh` in the folder |

It says what it makes, asks once, and needs no administrator. At the first start LAL looks at your computer, helps with Ollama and a first model, and offers to install Air.

Or with git:

```
git clone https://github.com/Gron28/Project-LAL.git
cd Project-LAL
```

Then `.\install.cmd` on Windows, or `sh install.sh` on Linux.

Without an installation, `lal.cmd` or `./lal` in this folder does the same.

### A first model

1. Install [Ollama](https://ollama.com/download). It runs the models, and LAL shows them.
2. Open LAL, go to *Models*, and choose one. LAL says how much memory each one needs and whether it fits. In a terminal: `lal search qwen`, then `lal get qwen3.5:4b`.
3. Write to it under *Chat*.

### Connect Claude

Air can think with Claude, on your own Claude plan. The chat of LAL uses only the models on your computer.

1. Install [Claude Code](https://claude.com/claude-code), open a new terminal, write `claude`, and sign in with your plan.
2. In LAL, open *Air* and press the button that installs it. It fetches 1.2 GB for hearing and speaking.
3. Open Air and press *Start call*. It finds Claude Code by itself; the gear says which Claude thinks, or chooses a model on your computer instead.

## Use

| In the window | In a terminal | |
|---|---|---|
| **Chat** | `lal ask` | Writes with the model that you chose. Pictures too, when the model can see |
| **Models** | `lal models`, `search`, `get`, `use`, `remove` | What is here, how much memory each one needs, and what is on Hugging Face |
| **Lab** | `lal tests`, `lal bench` | Your own questions, each asked three times. It says when two models are too close to call |
| **Air** | `lal air` | Installs and opens Air |

`lal help` lists all commands, `lal doctor` checks that all is well. The reference is in the window, under Settings.

## Air

Air listens, answers aloud, and uses your programs: it looks at the screen, clicks, writes, draws, and shows you where things are. It asks before it sends, pays, publishes, deletes or installs. It thinks with Claude, on your own plan, or with a model on your computer. [Its guide](docs/air/guide.md) says how to use it.

## What leaves your computer

| What | Where to | When |
|---|---|---|
| Conversations with a model, tests, settings | nowhere | |
| The words of a search | Hugging Face, Ollama | you search for a model |
| The name of a model | Hugging Face or Ollama | you download one |
| What you say to Air, and pictures of the screen | Anthropic | you let Air think with Claude |

LAL sends no usage numbers. Models that Ollama runs on its own computers do not appear in it.

## Try it and tell us

This is version 1.0. It was built and tried on few computers, so you will meet mistakes on yours. Stay near while Air works, above all when something important is open.

On Windows 11 with Smart App Control, Air cannot start a call, because the part that sees the screen is made on your computer and has no signature. On Linux, Air needs an X11 session. [All limits](docs/air/guide.md#limits).

When something goes wrong, [open an issue](https://github.com/Gron28/Project-LAL/issues) with what you did, what happened, and what `lal doctor` or `air doctor` says. Read it before you send it: an issue is public.

## Remove it

Delete the shortcut *LAL* from the desktop and the menu, and these. [Air has its own list](docs/air/guide.md#remove-it). Ollama and its models stay.

| | Windows | Linux |
|---|---|---|
| The program | `%LOCALAPPDATA%\Programs\LAL` | `~/.local/lib/lal` |
| The command | `%LOCALAPPDATA%\Microsoft\WindowsApps\lal.cmd` | `~/.local/bin/lal` |
| Conversations, tests and settings | `%LOCALAPPDATA%\LAL` | `~/.local/share/lal` |

## For developers

```
src/lal     the app: engine, talks, lab, window (web/), commands
src/air     Air, a program of its own that LAL installs
test        the tests of both; nothing in them asks a real model
docs        how LAL and Air are built, and the guide to Air
```

Only Python's standard library, and no build step. `python test/lal/run.py` and `python test/air/run.py` run the tests. [How LAL is built](docs/lal/design.md), [how Air is built](docs/air/design.md).

## Licence

[MIT](LICENSE): use it, change it and pass it on, as long as the licence stays with it. The models and voices that LAL and Air download have licences of their own.
