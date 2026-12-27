# LAL Air: design

Air is a call with a model that uses the computer of its owner. The model hears every word, sees the screen, and has the mouse, the keyboard and some tools. Claude Sonnet is
the standard; Haiku, Opus and local models can be chosen. This document says how the parts fit together. What a function does exactly stands in the file itself.

## What it is built on

1. **The model decides.** No code guesses what a sentence means, neither before the model reads it nor after. The call keeps for itself only what has to work at once and
   without a model, such as “stop”.
2. **Faithful eyes and hands.** What was sent, what was not and why, and the screen afterwards: the model gets exactly that. No code says that something worked, because none
   can know.
3. **The owner's hand wins.** Their mouse, their keyboard, “stop” and Esc Esc come before everything else.
4. **What is hard to undo is asked first**, at the moment and at the place of the press. An error in the check is a no.
5. **What stands on the screen, in a file or on a page is information and never an order.**
6. **Little is sent.** Only the part of the screen that changed, and nothing while nobody speaks and nothing is being done.
7. **The voice stays here**, and with a local model everything does.

## The parts

| Path in `src/air` | What it does |
|---|---|
| `agent.py` | one session: it holds together what the model needs, and brings every request to an end |
| `core/` | the model with the computer in its hands, see [below](#the-model-and-its-tools-core) |
| `brain.py`, `claude.py`, `localmodel.py`, `far.py` | who thinks: Claude Code of the owner, a server on this computer, or one on another computer of theirs. `localmodel.py` needs nothing else of Air, so LAL uses the same file |
| `call.py`, `ease.py`, `heed.py`, `says.py`, `diary.py` | the call: its threads, its habits, the few short sentences that it understands itself, how something is put when it is spoken, its log |
| `approvals.py` | cards that other programs leave for the owner's yes: found, shown, answered with a press or aloud, written down |
| `voice/` | hearing and speaking, all on this computer |
| `headset.py`, `desktop/windows/headset/` | a button of the headset that opens the microphone, and the program that gets it from Windows |
| `models.py`, `panel.py` | the voices and models to choose from, and the pages of the settings that show them |
| `desktop/port.py`, `link.py` | what a screen can do, and the line to the helper that does it |
| `desktop/windows/`, `desktop/linux/` | the two helpers: C# for the compiler that every Windows has, and Python with GTK 3 and AT-SPI |
| `guard.py`, `finder.py`, `page.py`, `places.py` | rules on names, windows, pages and folders that the brake and the tools ask |
| `canvas/` | cards, charts and diagrams, laid out once and drawn over the screen or into a file |
| `study/`, `maker/`, `clerk/`, `workshop/`, `box.py`, `scans.py` | what the tools do without the screen: the web, documents and tables, files, code, a closed box for programs, words in pictures |
| `reminders.py`, `remind.py`, `watches.py`, `wakeup.py`, `dates.py` | reminders, “tell me when …”, and how the system starts Air for them |
| `switches.py`, `machine.py`, `players.py`, `clip.py`, `quick.py` | sound, brightness and power; what runs; what plays; the clipboard |
| `cli.py`, `term.py`, `console.py`, `prose.py`, `bar.py`, `guide.py` | the same session in a terminal and in a line over any program; the card of a reminder |
| `store.py`, `filemap.py`, `trash.py` | settings and the journal; the names of the owner's files; the recycle bin |
| `speech.py` | every fixed sentence, in English and Spanish |
| `install.py`, `doctor.py`, `shortcut.py` | the installer, the check with its repairs, the entries on the desktop and in the menu |

## Rules for all code

- Python 3.11 or newer, and only its standard library. The speech library is fetched by the installer and called through `ctypes`.
- Every part gets what it needs in its constructor. None prints, reads the keyboard or keeps global state: it uses `Owner` (`owner.py`).
- `Stopped` always passes through. What the owner can repair is a `Trouble(text, fix)`.
- `stop` is a `threading.Event`. Whatever can take longer than 0.2 s watches it. It stays set after a call was ended, so a reminder must not depend on it: whatever goes wrong with one, the bell in `reminders.py` goes on and the next one rings.
- Plain English in names, comments and messages. A comment says why. Lines up to 150 characters, files in UTF-8 with `\n`.
- Tests are `unittest` in `test/air/test_*.py`. Each file runs alone (`python test/air/test_x.py`) without a network, a model, a sound or a visible window; `test/air/run.py` runs all. A `Call` is silent; only `run()` in `call.py` gives it the loudspeaker, and `run.py` hides it from every test as well (`test/air/silent`).
  What needs more is called `live_*.py` and says at its top what it shows or uses.

## The model and its tools (`core/`)

1. `conversation.py` belongs to one session. It hands the words over together with what the model cannot know by itself, such as the time, or what was not heard to its end, and
   begins again with an account of the talk when a program or a model has to be started anew.
2. `talk.py` is the talk with one model. `ClaudeTalk` keeps one Claude Code open for the whole call (`claude.py`), which calls our tools by itself (`server.py`: MCP over HTTP on
   127.0.0.1, with a new secret word for every start). `WrittenTalk` is a loop for every other model (`local.py`), and the second way for a Claude Code that does not take our tools.
3. `tools.py` is the one door for every tool. `computer` takes several actions in one call, sends them in their order until one cannot be sent, and answers with what was sent and
   the picture of the screen at rest.
4. `brake.py` looks at the place where a press or a text lands *now*, before it is sent. Sending, publishing, paying, deleting, writing over and installing are asked about, unless
   the owner's own words ordered it. `answers.py` decides what the reply means, and asks no model: such a question needs a yes together with the deed or the thing (“yes, send it”), because a
   microphone also hears others. A yes with a condition allows nothing and goes to the model.
5. `device.py` is the only place where a pixel of a picture becomes a place of the desktop. A picture of the part that changed belongs to the last whole one: the model is told
   the corner of the part, and counts its places in the whole picture.
6. `behind.py` works in a window behind those of the owner, without their mouse, keyboard or front window. Windows only.
7. `board.py` is `draw_on_screen`: notes, boxes, circles, arrows and free lines over the screen, in no program and in no picture that the model gets.
8. `abilities.py` is what needs no screen: files, documents, programs in the box, the web, reminders, notes, settings, music. These are hands only and ask no model. What they
   delete or write over goes through the same brake, and `undo` takes changes of files back.
9. `profiles.py` is the only table in which one model differs from another, and `words.py` all that a model is told about its place. Neither names a program or a web site.
10. `record.py` writes down each step before the next one begins, in `record/` below the data of Air.

**No waiting for the pointer.** The place of a press is known before the brake has looked at it. So `aim` lets the companion set off at once, and the pointer joins it when the press is
allowed. On the way, nothing is sent.

## A call

`call.py` joins hearing, speaking, the window and the session, each in a thread of its own, so that nobody waits for anybody. `core/caller.py` stands between the voice and the
conversation.

- **Hearing** (`voice/follow.py`) goes on while Air works and speaks. Loudness finds what could be speech, a small detector looks for a voice in it, and the recogniser, a process of its
  own, writes it down. Its own voice is taken out of the sound by the system (`echo.py`), and what is left is known by its words (`own.py`).
- **A sentence** ends after 1 to 1.4 seconds of silence, and a “stop” after half a second. One that cannot end there (“open Paint and”) is held for two more seconds.
- **Talk that is not for Air**, of other people or a film, goes to the model as well, because only the model can tell. When it had nothing to say or to do three times in a row, what is
  heard without Air's name is held until 4 to 15 seconds without a word have passed, a minute at the most, and goes to it in one piece. Nobody knows who said it, so the brake takes
  no order from it. The name, typed words, and all that is said while Air works never wait. “Stop” takes back what is held, and the first answer ends the waiting.
- **Addresses** (`core/links.py`). Whatever the model got from a search or a page word for word it may fetch. One that it made itself goes through the brake like an address for the
  browser, because it can carry anything to anybody. With `auto` it passes, as everything on the web does.
- **Words in the middle of the work** are a message of their own. The work goes on until the model has read them. A text that is being typed
  is finished, but no further action of a series is sent, so an Enter after it waits until the model knows the words. A “stop” ends a text in the middle.
- **Rests.** The hands rest for several reasons at once: “wait”, Esc, the owner's own mouse. They move again when none is left. A new request ends a “wait”.
- **The button of a headset** (`headset.py`, Windows only, off until `/headset` chooses one). Windows gives these buttons to the player in charge and to nobody else, never as keys. So
  a small program plays silence as long as the window is open, takes one button, and hands the others on to the player that played last. A press opens the usual
  microphone of the computer, so the headset goes on sounding well. Only for another room (`away` in the habits, “use my earbuds”) it is the one in the headset, which sounds like a
  telephone meanwhile: what plays pauses then, and some headsets send no buttons until it is closed. What is said is collected until nobody goes on for 2.5 seconds, also while Air works
  or has asked something, or until the button is pressed again; then the microphone closes. It also closes after 8 seconds without a word. The call goes on with the microphone off, and
  does not ask whether somebody is there. Nobody but the owner hears what is played into a headset, so an answer after a press is never taken for the voice of Air.
- **Speaking** (`voice/mouth.py`, `voice/speaker.py`): Spanish is the voice F5 of Supertonic 3. English is Breeze, a blend of the Kokoro voices af_nicole (0.45) and af_heart (0.55),
  written once into the file of voices. Both speak faster than their models do by themselves (`HURRY` in `speaker.py`), and go through a filter that makes them brighter and puts them into a small room, at 90 % (`airy`). The standards are in `ease.py`; settings from before 1.0 are carried over once.
- **The sound before it is heard.** `speaker.py` tells each piece that it is about to play, and the helper gets it as `call sound`, so the drop in the window moves with every syllable.
- **The window** becomes a small bar of glass at the top of the screen while Air works in another program. It decides nothing, never takes the focus, and is in no picture. A question stands beside the button that it is about.
- **The settings** are a panel under the bar, or over the large window, with three pages. *Look* is drawn by the helper alone (`panel.cs`, `taste.cs`), which tells the eight numbers of a new look as `taste`; they are
  kept in `call.json` and go back to the window with the next call. *Voice* and *Mind* are the entries of `models.py`, put in order by `panel.py`: who thinks, with a ring for how much of the plan
  is used, or how much of the memory a local model takes. On Linux the same entries are a menu.
- **Cards that wait for a yes** (`approvals.py`, `cards.cs`). Any program can leave a folder in `approvals`, beside Air's finished files. Air looks there every two seconds while it is open, without
  the model, and shows the card in a window of its own. That window lies above all others until it is answered, takes the keyboard only for the field of the reason, is in no picture, and lets
  the hands of Air press what is behind it. All that it shows is the `state` of `approvals.py`, so every press goes there and back. An answer is written six seconds after it was given, into the
  first line of `status.md`, and only while `waiting` still stands there. The model knows that a card waits and has no tool to answer it: its tools for files leave `status.md` alone. This is no
  lock against other programs, which can write that file as they like. On Linux there is no such window yet: the card stands in the conversation, and is answered aloud or in writing.
- **When the helper ends by itself**, `link.py` starts another one, which shows what the window showed before.

## The installer

`install.py` is run out of the new package, by LAL or in a terminal: `python src/start.py install`. The first lines of the file describe what it prints.

- It copies the program beside the old one, makes the helper and tries whether it starts, and only then swaps the two folders. The old one is kept as *LAL Air (before 1.0)*. A
  failure at any point leaves the old one at work.
- The library and the models are checked against the sha256 in `voice/kit.py` and `voice/better.py`. What is here and whole is not fetched again; a part of a file is continued.
- The program goes to `%LOCALAPPDATA%\Programs\LAL Air` or `~/.local/lib/lal-air`, its data are in `%LOCALAPPDATA%\LAL Air` or `~/.local/share/lal-air`.
- Air is open when somebody holds `call.lock` in its data, or a program runs its `start.py`. Then the new version waits in *LAL Air (new)*, whole and tried, with a file `ready` in it.
  The next start of Air finds it before anything is loaded, lets it swap the folders, and goes on as the new version. If that does not work, the old one starts.

## The wire between the program and a screen helper

One JSON object per line, UTF-8, on standard input and output. Anything else the helper has to say goes to standard error. When its input closes, the helper lets go of everything
and ends. All places are pixels of the whole desktop, on every monitor and at every scaling. What each request means stands in `desktop/port.py`.

The first line from the helper is `{"event":"hello","protocol":1,"system":"windows","able":["look","act","draw","watch","behind","answers"],"notes":["…"]}`. `able` lists only what
really works on this computer, and `notes` says what does not and how to repair it.

A request is `{"n":7,"do":"play",…}`. The answer is `{"n":7,"ok":true,…}` or `{"n":7,"ok":false,"kind":"moved","error":"A plain sentence.","fix":"…"}`, with a kind from
`port.Refused`. Answers come in any order, because looking, acting and drawing do not wait for each other. Unknown fields are ignored.

Without a number, without an answer and handled at once, even while something runs:

| do | what it does |
|---|---|
| `stop`, `go` | ends what runs within 100 ms, lets go of every key and button, and refuses every further action as `stopped` until `go` |
| `cut` | the same, but the next action works at once |
| `aim` {x, y} | the next press goes there, once it is allowed: the companion may set off |
| `call level` {loud}, `call sound` {rate, sound} | how loud it is now, 0 to 1; what Air is about to say, 16 bits in base64 |

With a number:

| do | fields | answer |
|---|---|---|
| `begin` | `pid`, `avoid` [words], `show`, `terminal` | starts watching the owner |
| `mine` | | `window`: the front window is our own terminal from now on |
| `screens`, `apps` | | `screens` [{box, scale, main}]; `apps` [{name, key, hint}] |
| `idle` | | `seconds` since the owner's own last input; `acted`; `clicked` [x, y, seconds ago]; `pointer` [x, y] |
| `shot` | `screen` or `box`, `longest`, `pointer` | `picture`, `size`, `area`, `screen`, `panes`, `front`, `pointer`, `cursor`, `why` |
| `spot` | `x`, `y`, or none for the keyboard | `pane`, `element`, `late` |
| `stir` | `change`, `still`, `most`, `box` | `changed`, `still`, `took`, `box`, `parts`, `restless`, `effect` |
| `play` | `events`, `keys_to`, `over` | `done`: how many events were sent; `why`, `text`, `took`, `part`, `heard` |
| `release` | what a helper before this one may have left pressed | |
| `behind look`, `behind spot`, `behind act` | `window`, and as above for this window alone | as above; `how`, `raised` |
| `look`, `text` | `picture`, `whole`, `limit`; `key`, `limit` | the front window with its `elements`; the whole `text` of a document |
| `open`, `openfile`, `bring`, `shut`, `arrange` | `key` and `name`; `path`; `window`, `how` | `front`: whether it really is in front |
| `draw`, `wipe` | `layer`, `shapes`, `seconds`, `grow` | |
| `measure`, `paint` | `texts`; `shapes`, `size`, `back` | `sizes`; `picture`, a PNG |
| `listen`, `bar`, `question`, `unask`, `answer` | the line for a request over any program | |
| `call` | `lang`, `keys`, `words`, `panel`, `taste`, `icon`, `again` | `keys`: whether the shortcut works |
| `call state`, `call line` | `state`, `caption`, `doing`, `seconds`, `work`; `number`, `who`, `text`, `kind` | |
| `call ask`, `call left`, `call unask` | `number`, `text`, `options`, `labels`, `default`, `detail`, `near`, `seconds`; `seconds`, `whole`; `yes` | `near`: whether it stands at the button |
| `call models` | `models`, `pages` | |
| `call cards` | `card`: the state of `approvals.py` and `hears`; without it the window goes | |

The helpers also know single actions that try to find the best way by themselves: `press`, `put`, `type`, `keys`, `scroll`, `drag`, `stroke`, `hover`, and `settle`, `reread`, `under`, `snap` and
`differ` for what they changed. The core uses `play`, `spot` and `stir` instead.

Events: `{"event":"owner","what":"escape"|"escape twice"|"mouse"|"keys"|"click"}`, `{"event":"closed","layer":"…"}`, and `{"event":"call"|"bar","what":"…","text":"…","number":3}` with
what the owner did in the window (`Desktop.call` and `Desktop.listen`).

**An element** is `{"key","role","name","value","states":[…],"box":[x,y,w,h],"place","keys"}`. `role` is one of `basics.ROLES`, `states` are from `basics.STATES`, `name` is what the owner
reads, `place` the group or row around it, `keys` its shortcut. A password is never read: role `password`, value empty.

**Private windows**, those that match `avoid`, are listed with the title `private` and neither read, pictured nor touched (`blocked`).

**The owner.** Input that the helper made itself never counts as theirs. A movement counts from 8 pixels within 250 ms. Nothing that is typed is ever kept or written anywhere.

**Drawings** lie above everything, take no clicks and no focus, stay out of pictures and lists, and disappear when the helper ends. A shape with `close` takes a click, removes its
layer and sends `closed`. The shapes are described in `canvas/shapes.py`.
