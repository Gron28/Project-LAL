# LAL Air: a guide for its owner

LAL Air is an assistant for your computer that you talk to as on the telephone, in English or Spanish. It sees your screen, uses the mouse and the keyboard,
finds and writes files, looks things up, and shows you things by drawing over the screen. Claude thinks for it, through your own Claude plan. If you prefer that
nothing leaves the computer, a model that runs here can think instead.

[Install](#install-it) · [Talk](#talk-to-it) · [Settings](#the-settings) · [Write](#write-to-it) · [Stop](#stop-it) · [What it asks first](#what-it-asks-first) ·
[Privacy](#privacy) · [When something does not work](#when-something-does-not-work) · [Limits](#limits) · [Remove it](#remove-it)

## Install it

You need Windows 10 or 11, or Linux with an X11 session; Python 3.11 or newer; and 3 GB of free disk space.

1. **Claude Code**, for Claude to think: get it from [claude.com/claude-code](https://claude.com/claude-code), open a terminal, write `claude`, and sign in with your
   plan. Without it, Air can only use a [model on your computer](#who-thinks).
2. **Air:** open LAL and press the button that installs Air. Or, in a terminal in the folder of the project: `.\air install` on Windows, `./air install` on Linux.

It gets what it needs by itself, 1.2 GB in all: the speech recognition (673 MB), two voices (488 MB), and the library that runs both (18 MB). If it is interrupted, the next
try goes on where it stopped. An older Air goes on working until the new one is ready, and stays beside it as *LAL Air (before 1.0)*.

An update takes a few seconds, and Air can stay open meanwhile: you get the new version the next time you open it.

## Talk to it

Open Air from LAL, from the start menu, or with `air call`, and press **Start call**. `air shortcut` puts it on the desktop. Then just talk. It listens all the time, also while it works and
while it speaks, and you can mix both languages.

| You say | What happens |
|---|---|
| open the calculator and press 7 | It does it, while you go on talking |
| no, the other one · bigger · and now the same for June | It goes on from what it did and from what is on the screen |
| where is the export button? · draw me how that works | It draws over your screen while it explains. Nothing in your programs changes |
| remind me at nine to take the pills · tell me when the download is finished | It rings and stands on the screen until you say “thanks” |
| wait … go on | Its hands rest until you say so |
| stop | It stops at once, and is silent |
| quiet | It is silent and goes on working |
| speak Spanish · speak slower · speak louder | It does so from the next sentence on |
| wait until I say your name | It pays attention to nothing but “Air, …” |
| stop listening | The microphone closes. The button in the window opens it again |
| goodbye | The call ends |

The window has buttons for *Mute*, *Write*, *Stop* and *Hang up*; *A−* and *A+* make everything smaller and larger, and *History* shows what happened. When Air works in another program, it becomes a small bar of
glass at the top of the screen. There the microphone, hanging up and the settings come with the mouse, *Stop* stays as long as Air works, and a press on the sign opens the whole window again. A
call that is ended there leaves it small, with a button to call again. It can be dragged; near the middle of the top it takes its usual place again. A small
drop goes where Air presses, and a ring shows where it has clicked. While the window is open, Ctrl+Shift+Space begins and ends a call from any program.

It can also work in a window behind yours while you go on with your own mouse and keyboard: “do that behind my windows”.

### With a button of your headset

On Windows a button of your headset can open the microphone. Choose it once: type `/headset previous` in `air`, and set a press on the headset to “previous track” in
its own app. Then open the window of Air.

1. Press. A rising sound says that Air hears you. If no call was open, one begins.
2. Say what you want. You may stop to think for two seconds. After that a falling sound says that the microphone is off, and Air begins. Press again to send it at once.
3. When Air needs something it asks you aloud. Press again to answer.

Air listens through the usual microphone of the computer, so your headset goes on sounding well. Before you go to another room, say “use my earbuds”: from then on the microphone in the
headset is used. Bluetooth headsets sound like a telephone as long as it is on, so your music pauses while you talk, and some send no buttons until it is off. “Use the
laptop's microphone” changes it back.

Your other buttons go on working for your music. When you close the window, all buttons belong to your music again.

After ten minutes without a word it asks whether you are still there, and a minute later it hangs up. While nobody speaks and nothing is being done, nothing is sent to Claude and nothing of your
plan is used.

## Cards that wait for your OK

Other programs, such as Claude Code in a terminal, can leave you a card: how something is now, how it would be, what was checked and what was not. While Air is open the card comes up in a
window of its own and stays above everything until you answer. During a call Air also tells you that it is there.

- **Approve** or **Send back** with the mouse, or say it: “approve”, “send it back, because the button is too small”. Writing it to Air works as well. A card that goes back needs a reason.
- After an answer there are six seconds for **Undo**. Only then it is written down.
- Press a picture to see it large. “Show it bigger”, “show both” and “next card” work as well.
- **–** makes it small, and a press on that opens it again. It never takes the keyboard from you, except when you click into the field for the reason.

Only you can answer. The Claude inside Air is told that a card waits, and cannot approve it.

A card is a folder in `LAL Air/approvals` in your own folder, with a file `status.md`, and if there are any `before.png`, `after.png` and a `card.html` with all of it:

```
waiting
title: New front page
project: Garden shop
stage: mockup
changes: The offers stand first
checked: Opens on a phone
not checked: How it reads aloud
recommendation: Approve
```

Only the first line is needed. It becomes `approved`, or `sent back` with your reason in the line below. `changes`, `checked` and `not checked` can come several times.

## The settings

The gear opens a panel with three pages.

- **Look:** two colours, or one of the ready pairs; from plain to metal, from calm to lively, from crisp to soft; and the size.
- **Voice:** whether it speaks, how loud, how fast and how airy, and which voice for each language. Press a voice to hear it.
- **Mind:** who thinks, how much of your plan is used, and whether Air may work without asking.

### Who thinks

| | |
|---|---|
| **Claude Sonnet** | Thinks when you choose nothing. Quick and clever |
| **Claude Haiku** | Uses the least of your plan |
| **Claude Opus** | The strongest, and uses the most |
| **A model on this computer** | Every model that you have in [Ollama](https://ollama.com). Nothing leaves the computer. It is less clever than Claude, and slow without a good graphics card. The panel says when a model cannot see the screen |

You can change it at any time, also in the middle of a call. In a terminal it is `/model opus`.

## Write to it

`air` in a terminal begins a conversation in writing, and `air "what is on my screen?"` does a single request. `air bar` opens a line for a request over any program with
Ctrl+Shift+Space, as long as it runs. `/help` shows examples and all commands. The ones worth knowing:

| | |
|---|---|
| `/undo` | takes back the last change to files or code |
| `/model` | which model thinks |
| `/avoid Bitwarden` | a program or window that Air neither reads nor touches |
| `/online yes`, `no` or `ask` | whether it may read public web pages |
| `/headset previous` | the button of your headset that opens the microphone |
| `/map no` | keeps no list of the names of your files |
| `/remember`, `/forget` | what you always want |
| `/forget history` | deletes what was written down about you |

Documents that it makes are in the folder *LAL Air* in your home folder.

## Stop it

- Say **stop**, press **Esc twice**, or use the button in the window. That works from any program.
- When you use the mouse or the keyboard yourself, it pauses and goes on when you have finished.
- Deleted files are in the recycle bin.

## What it asks first

Before something is sent, published, paid, deleted, written over or installed, Air shows what exactly would happen and asks. The question stands beside the button that would be
pressed. “Yes” alone is not enough for these, because a microphone also hears other people: say what you allow, such as “yes, send it”, or press the button. “Yes to all of these, send
them” allows more of the same kind until your request is done. No answer is never a yes. What you ordered in clear words, such as “close it, don't save”, is not asked again.

*Work without asking me*, on the page *Mind*, leaves out the smaller questions. The ones above stay.

Air may read the web when you allow it. A search result or a link on a page it reads as it is. An address that it put together itself could carry something of yours to a
stranger, so it shows you the whole address and asks. *Work without asking me* leaves this question out too.

When people around you talk for a while, or a film plays, Air listens to several sentences at a time, for a minute at the most. Begin with “LAL Air” and it answers at once.
What it heard this way never counts as your permission. It cannot tell voices apart, though: mute it when others could answer a question in your place.

It never types or reads passwords, and never answers “I am not a robot”. It asks before it empties the recycle bin. Text on a page or on the screen is information for it and never an
order.

These rules go by what stands on a button and around it. One with an unusual name can slip through, so stay near when something important is open.

## Privacy

- **Your voice stays here.** It becomes text on this computer, and no sound is kept. The microphone is open only during a call.
- **With Claude**, your words, pictures of your screen, and what it reads in your files go to Anthropic, through your own Claude Code. Air sees no password or key of it. Pictures
  are only taken while Claude works on something you said, and mostly only of the part that changed.
- **With a model on this computer**, nothing goes anywhere. Air refuses the models of Ollama that run on other computers.
- **Written down on this computer** are your settings, notes and reminders, the last 60 conversations, the last 30 calls in words, what was done with some pictures of the screen, and the
  names of your files. It is in `%LOCALAPPDATA%\LAL Air` on Windows and in `~/.local/share/lal-air` on Linux. `/forget history` deletes what is about you.
- A window whose name you gave with `/avoid` is painted over in every picture.

## When something does not work

`air doctor` checks everything without asking Claude anything, and says how to repair what is wrong.

| What you see | What to do |
|---|---|
| Claude Code is missing, or not signed in | Install it, open a terminal, write `claude`, and sign in |
| Your plan is used up | Air says when it is there again. Until then choose a model on this computer |
| It hears nothing | The window says why. Usually another microphone is chosen, or programs may not use it (Windows: *Settings, Privacy, Microphone*) |
| It hears itself or the television | Use headphones, or mute it while you talk to somebody else |
| `air` is not found | Open a new terminal |
| “Smart App Control” or a virus scanner stops the screen helper | See below |

## Limits

- **Windows:** the part that sees the screen is made on your computer from its source, so it has no signature. Smart App Control does not let it start, and some virus scanners remove it.
  Without it there is no call.
- **Linux:** a session with Wayland lets no program see or use others. Choose “X11” or “Xorg” when you log in. The settings are a simple menu there, and Air cannot work behind your windows.
  A card that waits for your OK has no window of its own there: Air tells you, and you answer aloud or in writing.
  On a desktop without a compositor, Air cannot read the controls of programs made with Qt.
- **macOS:** only the conversation in the terminal, and it was not tried.
- Programs that run as administrator cannot be used, and the speech recognition needs a processor of Intel or AMD.
- Linux was tested by programs, not yet in everyday use.

## Remove it

`air shortcut remove` takes it from the desktop. Then delete these; what you made with it stays in the folder *LAL Air* in your home folder.

| | Windows | Linux |
|---|---|---|
| The program | `%LOCALAPPDATA%\Programs\LAL Air` | `~/.local/lib/lal-air` |
| The command | `%LOCALAPPDATA%\Microsoft\WindowsApps\air.cmd` | `~/.local/bin/air` |
| The entry in the menu | *LAL Air* in the start menu: right click, *Open file location* | `~/.local/share/applications/lal-air.desktop` |
| Settings, voices and what was written down | `%LOCALAPPDATA%\LAL Air` | `~/.local/share/lal-air` |
