# Skydive-inspired local computer-use harness

Research assessment, 2026-12-22

## What OpenAI has disclosed

[Skydive's announcement](https://openai.com/index/meet-skydive/) describes a
GPT-6.1 Terra system that consumes ongoing desktop video and audio while
controlling the computer. Perception, model inference, and actions can overlap.
User input takes precedence. The product also supports interrupting an action
sequence and reviewing sensitive actions.

OpenAI reports action response improvements of 17× and up to 26×, depending
on the mode, over its previous computer-use deployment of the same model.
On OSWorld 2.1 it reports roughly two minutes versus eleven minutes at comparable
accuracy. These are results for OpenAI's system, with its model and infrastructure.

The [Skydive deployment safety report](https://deploymentsafety.openai.com/gpt-6-1-terra/skydive)
describes rapid policy checks and escalation to a slower evaluator when flagged.
Public material establishes the design direction. The exact internal harness,
weights, streaming protocol, and inference implementation were not available
in the sources examined.

## Local feasibility

Host observations: Ryzen 5 3600 (six cores, twelve threads), approximately 15 GiB
usable system memory, X11 desktop, xdotool, ImageMagick capture, and PipeWire.
The recovery plan describes an RX 6650 XT with 8 GB VRAM. GPU device access and
acceleration were not demonstrated from this sandbox. LAL v1 already retains
several local GGUF models, including Qwen3.5-4B. Matching vision projector,
functional vision inference, and concurrent decoding remain unverified.

| Capability | Local implementation candidate | Evidence and limits |
|---|---|---|
| Continuous observation | Browser DOM/accessibility events, window state, screen frames on demand | Host-driven structured observation can run independently of model requests. |
| Visual grounding | Screen crops, a compatible multimedia model, optional OCR | [llama.cpp multimedia support](https://github.com/ggml-org/llama.cpp/blob/master/docs/multimodal.md) accepts media; full-duplex token injection and local throughput need testing. |
| Screen annotations | Transparent, click-through X11 overlay using GTK 3 and Cairo | Python GI, GTK 3, Cairo and the GDK input-shape API are available on this host. Screen placement and compositor behavior still require a live test. |
| Offline research | Reuse LAL's local passage search and original-source reader | Existing P0a lookup and citation opening work offline. Model synthesis and research from selected desktop context need qualification. |
| Action loop | Small typed action protocol, isolated browser or test desktop | Local dispatch is feasible with existing tools; grounding accuracy needs measurement. |
| Interrupts | Host-owned cancellation token and queue, keyboard/mouse activity | Host can stop accepting new actions without waiting for model inference. |
| Speech | Incremental local transcription and local speech output | [whisper.cpp streaming example](https://github.com/ggml-org/whisper.cpp/blob/master/examples/stream/README.md); concurrent cost is unmeasured. |
| Permissions | Isolated session, allowlist and per-action checks | For Wayland, see the [RemoteDesktop portal](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.RemoteDesktop.html). |

## Proposed architecture

```text
                user request / pause / cancel
                            |
                     session controller
                            |
   desktop events --> latest observation --> local model
         ^                                     |
         |                             typed action candidate
         |                                     |
     postcondition <-- executor <-- policy / freshness check
                            |
                    local action trace
```

The controller owns a bounded latest-state buffer, the observation revision,
the current task, permissions, and cancellation. Observations contain accessible
elements and identifiers, active window, state changes, and a screenshot when
needed. Capture runs independently while the model is thinking. Keep the newest
state and coalesce redundant intermediate events.

The model proposes one typed action at a time: click(target_id), type(text),
press(key), scroll(direction), wait(condition), or done(). A separate executor
validates the target and observation revision, verifies that the permitted window
still has focus, and checks the precondition. After dispatch, it obtains a new
observation and verifies the expected effect. A superseded revision or user
intervention stops dispatch immediately and invalidates pending actions. The
controller can cancel generation when supported by the backend.

At first, permissions are deterministic and the permitted environment is a
disposable browser profile with local fixtures. Any action outside the contract
requires explicit human authorization. The model receives task-relevant
observations and has no access to an unrestricted terminal through this interface.

The principal benefit is reduced wasted inference on screenshots and obsolete
UI state, faster local execution, and measurable control over interruptions.
The assumption is that structured UI state is adequate for many common tasks.
The greatest risk is grounding and stale actions on a changing desktop. Require
freshness and postcondition checks, and add vision selectively where structure
cannot express the task.

## A contained experiment

After the baseline recovery and inference prerequisites, test a separate Desktop
job candidate using the same runtime and event/cancellation contracts as LAL.
Begin with read-only observation, local evidence lookup and visual guidance.
Expand to control of an isolated browser, then to opt-in desktop applications.

1. Use an isolated local browser fixture with a form, a table, a settings page,
   a search field, a modal dialog, and a deliberately changing target.
2. Establish a baseline using one synchronous observation and one action per
   inference turn.
3. Compare using the same model and tasks with asynchronous observation,
   revision-aware dispatch, structured element identifiers, and cancellation.
4. Measure task success, wrong or stale actions, median and p95 observe-to-action
   latency, first-token latency, stop latency, RAM/VRAM peaks and swap activity.
5. Test interruption before dispatch and while an action is in flight.
   Aim for a host-side stop response under 250 ms, with no additional queued
   action after cancellation. Establish model decision latency empirically.
6. Add visual grounding using one compatible model candidate for applications
   where structured access is incomplete. Add voice after the action loop
   works under measured resource limits.

OSWorld's [public benchmark repository](https://github.com/xlang-ai/OSWorld-V2)
can inform later evaluation. The small fixture suite is a cheaper first test on
this hardware and can run without network access.

The largest feasibility uncertainty is model latency and vision accuracy under
an 8 GB GPU budget. Mitigation: start with the existing small text model, avoid
simultaneous model residency, and compare controlled local runs before choosing
another model or improving the UI. Even a modest model can benefit from a
reliable host execution loop.

## Desktop research and visual guidance

The intended experience combines an offline reference librarian and an interactive
desktop assistant. It can help a person understand the software or document
currently open, consult the local library, and point to the relevant screen
element. OpenAI's [Skydive announcement](https://openai.com/index/meet-skydive/)
describes screen annotations and drawings, adjustable interaction speed,
continuous collaboration, and text or voice input. These are valuable product
capabilities even when local model responses take seconds.

### User capabilities, in priority order

| Capability | First useful implementation |
|---|---|
| Ask about the screen | Explicit session, selected window or region, text question about visible content, honest uncertainty when the content is unreadable. |
| Research from context | Query the existing local library using visible text, a selected document or a manually supplied term. Return source passages, edition/date, and openable citations. |
| Guide a person | Circle a menu item, outline an input, draw an arrow or display a short explanation in place. Let the person perform the step and observe its result. |
| Show the evidence | Present a compact answer and source link alongside a highlight; open the original local source on request. Distinguish what is seen on screen from what the library establishes. |
| Collaborate on tasks | Propose the next interaction, perform it within a granted session if appropriate, verify the effect, allow revision or cancellation at any moment. |
| Speak and listen | Push-to-talk locally at first, later incremental transcription and optional local speech output. Keep typed requests available. |

For example, a user reading a CSV import dialog could ask why the data is in a
single column. LAL can inspect the active dialog, retrieve the installed-version
CSV documentation, explain the delimiter setting, and highlight the appropriate
control. The guidance can update when the user changes the delimiter. The
research passage stays accessible independently of the annotation and model.

### Implementation boundaries

- Research receives a bounded selection or query and returns the existing
  passage IDs and locators. It remains a read-only service. The session
  controller arbitrates its use of the shared model with desktop reasoning.
- The desktop observer supplies app identity, window geometry, observation
  revision, accessible controls, selected text and optional screen crops.
  Prefer event notifications and sample changing frames; use expensive visual
  inference only at meaningful changes or when a question requires it.
- A small GTK/Cairo overlay renders typed primitives such as
  `highlight(target_id)`, `arrow(from,to)`, `label(target_id,text)` and
  `clear()`. Coordinates are resolved by the host, transformed from window
  to screen space, and clipped to the active observed surface. An independent
  process handles rendering, so model inference does not make the UI freeze.
- Overlay regions pass input through to underlying apps. A visible session
  control and independent stop shortcut remain available. Hide stale
  annotations when the window moves, changes or loses focus, and exclude
  the overlay from model observations so feedback does not compound.
- Default to guidance and visible-source observation. Grant interactive
  control separately, scoped to the selected app/session. Pause when the
  user takes over, and require approval before externally consequential
  operations. Keep screenshots, audio and sensitive UI text ephemeral.
- Record operation timing, local citation IDs, action outcomes and user
  cancellations. Save a screenshot or transcript only at the user's request.

### First acceptance milestones

1. Display a native, movable-window-aware highlight and label over a local
   test fixture. Verify typing and clicking pass through, escape clears it,
   stale coordinates are discarded, and the overlay exits cleanly.
2. Retrieve an actual P0a documentation passage from a selected text question
   and show its citation beside an element from the same fixture without
   internet access or any control permission.
3. Complete the CSV guidance example with the local model, including a
   deliberately incorrect delimiter, an ambiguous control, and relocation
   of the dialog. Check that the user gets an actionable explanation and a
   genuine original citation. Measure end-to-end latency and resources.
4. Enable one verified click in the disposable test fixture and test user
   cancellation, action freshness, and postcondition handling.
5. Add a compatible vision model and voice only after measuring the first
   four milestones. Test image grounding on a non-accessible app surface.

GTK 3 and Cairo are locally available, so the overlay can be prototyped with
existing system bindings. Native X11 placement and event passthrough are still
unverified. The main uncertainty for guidance is selecting the correct target,
especially in applications with incomplete accessibility trees. Use stable
element identifiers when available, allow a manual target selection when
ambiguous, and assess visual grounding before enabling broader interaction.

## Relationship to the recovery plan

This assessment proposes a future experiment. P0a remains the offline library
packet. Keep Research read-only and retain the planned terminal-only Work
contract during baseline implementation. A Desktop job can become a separate
capability after the local runtime, cancellation, and safety boundaries are
established. No model was started or installed for this assessment.

## First implementation

Run `./lal2 desktop` from the successor repository on the existing X11
desktop. This starts the native assistant with the offline library.

1. Choose a window and switch to it before the three-second countdown ends.
2. Enable **Live preview** to sample the selected window while it is active.
   Use **Refresh** for an explicit new capture. Screen images exist in memory.
3. Drag in its preview to select a region. Choose a rectangle, circle, or
   arrow, and optionally attach a label. The transparent overlay passes
   mouse events through to the underlying application. Highlights clear
   when the target moves, loses focus to another application or expires.
4. Use a local search query or selected X11 text. **Essentials only** is
   enabled initially. Uncheck it to include the full Wikipedia archive.
   Select a result to inspect the passage and use **Open source passage**
   to reopen its locator against the original document. A selected source
   can label a screen highlight directly.
5. Use **Stop observing** to release the target and its preview. Escape
   while the assistant has focus clears its observation and pending lookup.

The first build uses existing GTK 3 and Cairo, has no model dependency and
does not install a service. Screen selection and annotation placement are
manual. Local interpretation by a model, automatic visual grounding, voice,
and action execution remain to be implemented after runtime qualification.

Verified on a disposable composited Xvfb display, with external networking
denied: actual window capture, rectangle/circle/arrow rendering, pointer input
delivered to an underlying fixture, source search and original passage opening,
stale-window clearing, and live refresh. The test fixture supplies the active
window because the test display has no window manager. The host's real X11
active-window API was also confirmed. Physical interaction on the owner's
normal desktop remains untested. The regression test is
`test/desktop-smoke.py`; run it on a disposable Xvfb display with xcompmgr
running and `LAL2_TEST_DISPLAY` set to that display.

## Implementation record, 22 December 2026

`./lal2 sky` implements the loop described above. `README.md` explains its use. This section records what was measured on this
computer (Ryzen 5 3600, RX 6650 XT 8 GB, Ollama 0.32.3) and why the design differs from the proposal.

### Model choice

Each model was asked for the centre of three buttons on one 1280 × 720 test picture (0–1000 coordinates) and to write one or
more Blender scripts. These are small samples that guided a choice, not benchmarks.

| Model | Largest click error | Warm decision | Script writing | Role |
|---|---|---|---|---|
| qwen3-vl:4b-instruct | 14 | 0.7–0.8 s | Runs with guidance; parts often misplaced | Looks and decides |
| gemma4:e4b | 53 | 1.6 s | Best structure for its speed, 43 tokens/s | Writes scripts |
| gemma4:12b | not measured | not measured | Careful, but 14 tokens/s and partly outside the GPU | Optional writer |
| qwen3-vl:4b plus qwen3:8b as writer | – | – | First script invented an import; second timed out | Not used |
| qwen3.5:9b | 105 | 3.8 s | Longer and weaker than gemma4:e4b | Rejected and removed |

Specialised click models such as Holo 3.1 4B (Apache 2.0) were found but not tested: clicking is not the present bottleneck.

### What made small models reliable

1. **Separate deciding from writing.** One reply that both chose an action and contained code produced fragments.
2. **Give facts instead of asking for judgement.** The Blender channel measures the result and reports hidden, floating and
   overlapping parts with their position. The Python channel receives the real beginning of each file.
3. **Raise the level of the building blocks.** General functions (`box`, `panel`, `rod`, `chart`, `document`) removed most errors.
   They are not tied to a task, and the full language stays available.
4. **Let the program judge.** Quotations, numbers, file changes and control states are checked by code. The model's own claim
   of success never sets the outcome; a refused check gives `unconfirmed`.

5. **Exchange models rarely, and cleanly.** Both do not fit in 8 GB together and an exchange takes about 15 seconds. The writer
   is used for new designs and repeated failures; the first model writes routine scripts and small corrections. Loading one
   while the other still held the memory left part of it on the processor: 7–24 tokens/s instead of 45–61. Sky now unloads
   the other model first and keeps one context size per model, because a changed size also reloads it.
6. **Do not ask a model what code already knows.** Direct requests are matched by `src/sky/reflex.py`, and several visible
   buttons can be pressed in one decision, with a check after each.
7. **Judge blind.** Asked whether a picture shows a boat, the model saw one in a pole on a plank. It now describes the picture
   without knowing the request, and a second question compares the two. On eight renders this rejected seven that a person
   also found lacking; it accepted a chair whose back was only two posts. A picture judged "no" can never end as `completed`.
8. **Check order and storage in code.** In one round of six tasks, all reported `completed` and three were wrong: a form's button
   was pressed before the form was filled, a similar setting was changed instead of the named one, and a total was put in the
   wrong place. Code now notices results older than their input and an Apply that stores nothing, and each requirement must name
   the control, cell or file that proves it. Sheets are read with their cell addresses.
9. **Give the model the action it reaches for.** It kept typing a whole form into one field. `fill` now sets several fields in one decision
   and reads each back; two web forms then came out right in 44–46 seconds.
10. **Show what is hidden.** The writer sees the cells of a spreadsheet, and the driver is reminded what the other tabs of a window hold.

### Differences from the proposal

- Real applications were included from the start, on a private X server with its own session bus, home and no network. This
  contains mistakes better than a browser fixture and tests real programs.
- Observation happens before each action and again just before it is carried out, not in a continuous stream. A changed window
  or control cancels the action. Continuous video, audio and voice are not implemented.
- GTK 4 programs report wrong screen positions, so their controls are positioned from the window and pressed through the
  accessibility interface.

### Safety review

A separate review found, and proved with harmless probes, that a script could make the host write through a link into the
owner's files, that a program on the private desktop could load code into the agent through GTK settings, that the system's
name service was reachable offline, that a failed script's changes were kept before its repair ran, and that a verdict without
checks counted as success. All were fixed; `test/sky_test.py` covers links, local services, undone attempts and empty verdicts.

### A mistake worth remembering

The first private display was started with `-displayfd` and `-nolisten local`. Without the abstract socket the server could not
see that display `:0` was in use, took that number, and replaced the owner's `/tmp/.X11-unix/X0`. Numbers are now chosen from 200
upwards after checking the lock, the socket file and the abstract socket, and `test/sky_test.py` checks that the owner's socket is
unchanged.

### Voice and the Windows laptop

Speech uses Moonshine 0.1.6 (small models) on the processor, in a sandbox without network. With 14 spoken commands per language from
a synthetic voice, English gave 8 to 10 exactly right and Spanish 0 to 2; long Spanish sentences came out nearly right. No human speech
was tested. After release the text arrives in 0.2 to 0.6 s. Because of these errors, words are shown for confirmation, not carried out.

The laptop client (`clients/windows`) lends its screen to the agent over SSH; `src/sky/laptop.py` takes the place of the local screen.
Its conversation, file sharing and permission rules were tested here with a pretend desktop. Reading windows, clicking and typing on
Windows itself have only been compiled against stand-in definitions, and the owner has since run it: connecting and writing in Notepad worked. The panel (`widget.cs`) was clicked through here under Mono; its pointer, pressing through UI Automation and pausing on Windows itself are not yet proven. It never uses the owner's mouse: controls are pressed through UI Automation, otherwise by window messages, which some programs ignore.

### Open limits

- `lal2 ask` answered one of three trial questions well. A Spanish question about burns got an off-topic answer, and the newest Blender version
  was not found online: article names with “Wikipedia” added are not found, and one weak statement ends the search.

- Three-dimensional layout by a small model is approximate. A chair and a house came out right; a sailing boat failed every time,
  also with gemma4:12b, which finished no script in 12 minutes.
- The final check is done by a small model too. It lowers the number of false successes but cannot rule them out.
- `write_table` changes only the differing cells of an existing spreadsheet's first sheet, through LibreOffice. A test shows that formulas
  survive in .ods and .xlsx; formatting and further sheets are left alone by design but have no test. Sorting rows replaces moved formulas
  with their values.
- Settings spread over several tabs are unreliable: in Qt5 Settings the driver set the number but took "Dialog buttons layout: Windows" for
  the style, in four runs of four. The final check caught it in the last three.
- On the real desktop, whether an action is sensitive is judged from the control's name in English and Spanish. An unlabelled
  control with a serious effect would not be recognised. The private desktop is therefore the default.
- With `--online`, a program could still reach web servers (ports 80 and 443) on this computer and the local network. Other
  local services and the owner's screen are blocked by Landlock. Personal files stay hidden.
- Programs that neither expose controls nor can be scripted depend on vision alone, which is the least reliable path.
