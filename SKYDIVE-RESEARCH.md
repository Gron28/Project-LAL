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
Begin with the local text model and structured browser observations. Expand into
a visual desktop only if the baseline exposes a real need.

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
6. Add visual grounding using one compatible model candidate only if structured
   access leaves important tasks unavailable. Add voice after the action loop
   works under measured resource limits.

OSWorld's [public benchmark repository](https://github.com/xlang-ai/OSWorld-V2)
can inform later evaluation. The small fixture suite is a cheaper first test on
this hardware and can run without network access.

The largest feasibility uncertainty is model latency and vision accuracy under
an 8 GB GPU budget. Mitigation: start with the existing small text model, avoid
simultaneous model residency, and compare controlled local runs before choosing
another model or improving the UI. Even a modest model can benefit from a
reliable host execution loop.

## Relationship to the recovery plan

This assessment proposes a future experiment. P0a remains the offline library
packet. Keep Research read-only and retain the planned terminal-only Work
contract during baseline implementation. A Desktop job can become a separate
capability after the local runtime, cancellation, and safety boundaries are
established. No model was started or installed for this assessment.
