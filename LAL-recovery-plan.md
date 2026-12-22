# LAL v2 · An offline reference library and practical workbench

**Decision record and implementation plan · 15 December 2026**  
Replaces the in-place recovery proposal. The existing project at `230169db` is a source of evidence and reusable parts. All implementation belongs in a separate sibling repository, proposed as `/home/gron/Desktop/local-ai-lab-v2`. No successor has been created yet.

## 1. What the first release earns

**Non-negotiable acceptance condition.** Start from a powered-off machine with no internet, no login service, no warm caches and no working GPU. Find and open useful evidence immediately. With local inference available, answer a question from that evidence and create a tiny tool that still works after LAL exits. Internet access is an explicit enhancement. The library remains useful even if inference fails.

The machine can only answer from material it has. A dated archive cannot establish live hazards, current routes, service availability, current vulnerabilities or the safety of an unfamiliar device. State exactly what is missing. Preserve the original source for inspection.

The practical question is how much work this particular machine can take off the owner's hands without making the owner redo it to find out whether it worked. Spend roughly three of every five acceptance cases on practical work and two on research. Both capabilities must qualify independently.

| Job | What the owner hands over | What comes back | What earns trust |
|---|---|---|---|
| Work | A small practical need, sample input and expected output, or a local repo with a failing check | A portable script with an example and checks, or a diagnosis and reviewable patch | Independent examples and edge cases pass without network access. A patch additionally fixes a reproduced failure |
| Research | A question in English or Spanish, by default against local collections | A short answer with clickable supporting passages, dates, disagreements and gaps | The cited text actually supports each material claim in the right scope, version and timeframe |

Start both jobs from the terminal. Once the underlying results work, expose Research in a small local web page. Work stays in the terminal. A run produces a self-contained result that can be reopened without a server or model. No manual choice of workflow, agent, reasoning level, context size or model on the normal path.

**First milestone:** find and open a real local Wikipedia article and a saved manual offline, without AI. **Second:** create a standalone tool and verify it without downloads. **Third:** answer from local material, then withdraw a claim when the decisive passage disappears. Prove these before web search, a dashboard, model shopping or data migration.

**Scope assumptions.** Linux first. Use Node for LAL itself, Python standard library for portable scripts and Node for initial repo fixtures. No promise of autonomous daily coding. All inference, evaluation and ranking stay local on the existing machine. Free public search and retrieval require an explicit online request. Offline operation is the default even after connectivity returns. No automatic synchronization. No paid fallback, external model, cloud judge, remote embedding API or external telemetry. No queries leave Work. Do not expose either job to the network as a service.

**Where to start.** Start at §4 P0a. P0b proves practical creation. P1 proves local synthesis. P2 adds diagnosis and repair. P3 is the outage drill. P4 packages what qualified. P5 is optional online research. §§5–6 are decision aids for failures, not a backlog. §7 defines what can ship. All limits and thresholds are proposed engineering defaults.

## 2. What the old system teaches us

Read-only inspection covered executable paths, model headers, settings, stored runs, SQLite aggregates, logs and benchmark output. No fresh inference or end-to-end trials were run. Results are historical and heavily affected by experiments. Old Markdown is not an authority for acceptance.

| Verified observation in v1 | Decision in v2 |
|---|---|
| Both saved selections were FrogNano 4B. The coding harness defaults to modified Fable Heretic 9B. The stock 9B is absent from the inspected GGUF roots. Smoke defaults to port 8770 and a different 4B name while startup defaults to 3130. | Resolve one profile, identify the loaded file by hash, and prove it from the actual entrypoint. Never pick the first installed file. |
| The November 9 FrogNano campaign had 13 zero exits and 6 passes in 14 runs. Two inventory attempts hit unrelated ancestor graphics types. Two trials changed protected files. Both boundary attempts missed invalid null options. | Run isolated fixtures, test the grader against known fixes and plausible wrong ones, and distinguish setup, behavior and integrity. No ranking from old scores. |
| A headless check is optional. Skipped verification can return normally. The runner reads an exit code from displayed output. Interactive verification follows a different path. | The program owns check execution and reads native process status. A model cannot declare success. |
| Research from the web UI enters a general executor with automatic approval. The separate call-research engine reads the first 3,500 characters, can discard short table cells, and assigns citations through term overlap. | Research has no code executor or project access. Preserve passages and IDs before writing. Never assign the nearest URL after writing. No misuse was established. |
| In eight saved call-research sessions, 49 source entries were read and 33 failed. Two reports remained. One listed four URLs but only one distinct numeric inline citation. Of 34 stored browser_search results in deep-research conversations, 12 were duplicate refusals. | Surface retrieval failures, deduplicate centrally and stop on sufficient evidence or an explicit budget. Missing reports may include cancelled runs. |
| Host evidence shows Ryzen 5 3600, RX 6650 XT with 8 GB VRAM, 16 GB RAM and about 20 GiB free on the system volume and 547 GiB free on the separate /mnt/data disk. Models occupy 32 GiB. Two Vulkan device losses appear in logs. | Reuse weights read-only. Serialize model use. Measure memory, swap and time. Device-loss cause remains unknown. |

**Audit anchors** in v1 for the implementing agent

- `bin/lal:35–67`, `scripts/codex-harness-ab.mjs:12,222,447–497,538–550`, `benchmarks/codex-harness-ab/fixtures.mjs:40–70,276–354`. Historical report at `web/.data/codex-harness-ab/2026-11-09T02-06-37-123Z/summary.json`.
- `apps/cli/packages/cli/src/nonInteractiveCli.ts:978–1027,1819–1841,2303` and `utils/finishGate.ts:131–169` alongside it.
- Under `web/src/`, see `app/agent/agent-chat.tsx:749–765`, `app/api/agent/loop/route.ts:211–250`, `lib/agent-tools.ts:17–32,585`, `lib/research/engine.ts:130–185,256–284`, `lib/research/memory.ts:83–93,147–164` and `lib/research/extract.ts:9–34`.

**Immediate operating recommendation.** Leave v1's auto-approved Research path unused during the rebuild. Keep owner state intact. Do not start v1 to satisfy a v2 test. v1's launcher can change service and Tailscale state. Its runtime includes broad process cleanup. The new runner may only stop its own child.

## 3. Keep the design small

Use Node 24 and small TypeScript modules with erasable types, direct Node tests, pinned local development types and a typecheck. Node 24.11.0 is already available. No build pipeline for the first CLI. No inherited monorepo, browser framework, database, workflow language, plugin system or forked terminal client. A dependency is justified when it eliminates substantial correctness work, especially parsing HTML. Pin it and test it on the failing example.

    lal2 work       → examples → generate script → independent checks → portable files
                    → reproduce → select code → propose edit → run checks → diff
    lal2 research   → local search → open source → optional synthesis → check citations
                             shared local model call and run record

Two ordinary functions own the two sequences. Local search returns useful results before any model launch. Share only model access, budgets, cancellation, local result storage and timing. Keep project execution and public fetching in different modules with different permissions. The model receives a bounded input and returns data. It cannot execute commands, choose its own permissions, change the success criteria or launch other models.

**One useful simplification across both jobs:** give the model a small set of addressable inputs. Work returns a replacement for an existing block ID or the body of a new script in a host-defined output slot. Research returns a claim tied to existing passage IDs. The application owns paths, URLs, hashes, diff generation and citation rendering. This avoids asking a small model to reproduce line offsets, navigate a browser, write shell syntax or keep track of a bibliography. Do not invent a common language for patches and claims.

### Minimal contracts

| Object | Required behavior |
|---|---|
| Host profile | One local config outside source control. Missing inference never blocks search or direct reading. Absolute engine and GGUF paths, hashes, launch arguments, context and output limits. Print the resolved identity in diagnostics. Fail clearly on mismatch. Never import v1 settings or prompts. |
| Local call | A purpose, bounded messages, output schema, token and wall limits, abort signal. Capture actual runtime identity, finish reason, prompt/generated tokens and time. Reject malformed, truncated and out-of-range output. Allow one correction inside the job budget. |
| Run | Private directory under a v2-only state root. Persist input digest, version, profile hash, event sequence, stage durations, check or citation references, outcome and artifact hash. Write to a temporary file then rename. Reload without inference. Keep raw private inputs and model reasoning out of logs. |
| Result | Work returns diagnosed, proposed, verified or blocked. Research returns sources, answered, partial or insufficient. Both can fail, stop or be interrupted. An outcome includes the reason and remaining uncertainty. A successful process exit only signals that a result was written. |

Suggested CLI contract for future implementation, shown from the v2 checkout. These commands do not exist yet.

    ./lal2 research --sources "How does a rain gauge measure rainfall?"
    ./lal2 work "Create an offline CSV inventory reconciler using these example rows"
    ./lal2 work --repo ./fixtures/window --check window "Fix inclusive window handling"
    ./lal2 research --corpus ./fixtures/releases "When did the default change?"
    ./lal2 research "¿Qué cambió entre estas dos versiones?"
    ./lal2 show RUN_ID

The example uses an explicit fixture check for Work and a frozen collection for Research. Normal use should infer a known check when unambiguous and otherwise ask once. No model-provided command strings. A runtime failure exits nonzero. Machine callers must inspect the outcome. Never label a proposal as verified.

### Salvage rules

| Existing part | Allowed move | What stays behind |
|---|---|---|
| llama.cpp Vulkan binary and libraries, GGUFs | Reference absolute paths read-only. Check licensing, identity, dependencies, readiness and a structured completion. Later pin a standalone bundle. | `lab.ts`, implicit model scanning, fallbacks, process-wide kill logic and v1 state |
| `web/src/lib/bm25.ts`, research reader and URL checks | Test pure ranking first. Port a small function with attribution only if it beats a simpler implementation or avoids substantial work. Recheck redirect and address handling. | Truncation rules, substring citation scoring, browser tool loop, voice and image machinery |
| Fixtures, artifact checks and CLI tests | Reuse as development examples after independent calibration. Preserve applicable licenses. | Harness home, shared node_modules, automatic approvals, heated leaderboard comparisons and old scores |
| Data, pairing, history, adapters and old projects | Leave untouched and readable in v1. Inventory only if needed for cutover. | Any runtime import, service dependency, prompt, persistent memory, unreviewed settings or automatic migration |

No remote pairing is needed for a loopback-only successor. Defer authentication migration until there is a real remote-use requirement. Do not copy v1 and delete down to size.
## 4. Build order and acceptance

Each packet is one assignment. Keep its work in v2. The paths below are suggested ownership boundaries. Add files only when used. Start with the failing case, implement the smallest change, then replay the real entrypoint. Do not move forward on a mocked success.

### P0a · Open the existing library with the machine offline

**First assignment.** Use an independent v2 directory and private state. Record v1 status before and after. Do not change mounts, services, network configuration or any original archive. No model code in this packet. Confirm the sibling destination is new or belongs to this effort. Create an independent repository there when execution is authorized. Keep v1 read-only. Record its HEAD and dirty paths before and after. Verify the owner state root, temp directory, binary paths and free disk.

**Observed on 15 December.** The SATA volume mounted at `/mnt/data` has roughly 547 GiB free. It already contains `Kiwix-Archives/wikipedia_en_all_maxi_2024-01.zim` (102.34 GiB). Read-only inspection found ZIM header magic, the expected file length from the checksum offset and entries for title and full-text Xapian indexes. This does not verify their contents or archive integrity. A Windows Kiwix distribution is present. Linux Kiwix tools were absent from the current command path. The volume reports fuseblk. Treat it as removable from the application's point of view and test actual availability after reboot.

1. During connected preparation, obtain a pinned Linux [Kiwix reader](https://get.kiwix.org/en/solutions/applications/kiwix-reader/) and [Kiwix tools](https://github.com/kiwix/kiwix-tools). Retain verified installers, dependencies, licenses, provenance and a plain-text recovery note offline. Use the packaged reader to open real articles independently of LAL. Validate the archive with supported integrity tooling on reliable power. A local checksum records future changes but does not prove original provenance.
2. Use the existing ZIM index via kiwix-search or the supported local library. Retrieve article content by archive ID and entry path. If kiwix-serve is needed, bind only to loopback. No wholesale extraction, embeddings or second Wikipedia index. Give the owner an independent route to open a source when LAL is broken.
3. Add a small read-only directory of approved manuals and local documents. Index plain text and text-based PDF pages with filename, edition, page, heading and digest. The host has pdftotext and Python SQLite FTS5. Start with lexical search. Use one rebuildable small index on the system drive if necessary. Flag scans with no text. Preserve original tables and diagrams in the reader. Never search unrelated owner files by default.
4. Return a ranked list with archive edition, title, passage and stable offline locator. Opening a citation must work without a public URL. An English-only source may need an English query. Include Spanish material and a small bilingual synonym list for important topics before relying on generated translations.
5. Keep a compact essentials folder on the system volume, a separate tested copy on a phone or low-power reader, and a printed one-page index for time-critical information. Confirm actual device compatibility. A second partition on one machine is not independent recovery.

**Exit:** with remote traffic denied and the model path deliberately unavailable, find an article by title and another by text, open a cited local PDF page, and reopen after a fresh process. Test the missing-disk case with a simulated absent path. The essentials folder must still work. Report cold and warm lookup timings and measured disk use. Save an offline recovery note that itself needs no special reader.

### What to store, in order

| Collection | First content and reason | Maintenance |
|---|---|---|
| Essential local references | Locally applicable official civil protection guidance, first-aid references from recognized providers, contacts, meeting plans, local maps, equipment manuals and safe shutdown instructions. If Argentina is the intended region, start with [SINAGIR](https://www.argentina.gob.ar/sinagir/recomendaciones-para-protegerte). | Show region, publisher, revision and last checked date. Review before each season and after relevant changes. Prioritize the original instructions for high-consequence decisions. |
| Practical computing | [Python 3.12 offline docs](https://docs.python.org/3.12/download.html), Linux manuals, Node docs, device datasheets, board pinouts and vendor repair guides for owned equipment. Stock known-good signed software, drivers, firmware and recovery media for the exact devices. | Match the installed versions. Keep reference files separate from executable installers. Test a clean offline setup. |
| Defensive connectivity | Manuals for the actual router and adapters, approved access setup, local diagnostics, trusted hotspot configuration, device recovery and [CISA public Wi-Fi guidance](https://www.cisa.gov/sites/default/files/publications/Best%20Practices%20for%20Using%20Public%20WiFi.pdf). | Keep credentials out of the index. Cover owner-managed or explicitly authorized networks only. No credential guessing, bypasses, arbitrary device writes or autonomous changes. |
| General reference | Reuse English Wikipedia first. The [Kiwix archive listing](https://lb.download.kiwix.org/zim/wikipedia/) shows a Spanish October 2026 illustrated edition around 34G and an August text-focused edition around 11G. Choose one after checking current sizes, language needs and diagrams. | Download while connected only. Stage the replacement, verify integrity and representative searches, then switch a manifest pointer. Keep the previous edition until rollback works. No background updates. |

Start with about 20 recurring or high-value questions. Record the best local source and acceptable answer or explicit limitation for each. Fill uncovered topics before collecting more encyclopedias. Freeze this list separately from the blind release tests. During P3, require an offline original for every priority item marked essential, and record the number of remaining questions covered. An honest gap earns no coverage credit.

For an owned device, find the matching manual revision, identify units in a saved telemetry sample, then summarize the sample with a checked script. Repeat with a mismatched revision and require uncertainty. For authorized Wi-Fi, locate the adapter guide and interpret a redacted local status report offline. Neither exercise needs live device access. Keep both within Research and Work.

### P0b · Create a tiny offline utility

**Own** the Work entry in the existing CLI, `src/local.ts`, script generation and the isolated runner. Check for existing GPU workloads. If another service owns the GPU, report it without terminating it. Availability of `bwrap` was observed. Its ability to isolate a process on this host still needs testing.

Invoke the existing `llama/llama-b10807-unified/llama-server` on loopback with one slot and `models/qwen3.5-4b-stock-q4.gguf`. Verify actual supported flags. Start at 16K context and 2K output. Use a private temporary directory, explicit readiness deadline, single instance lock, and owned-child cleanup on exit. Confirm the correct model is loaded and a valid structured response can be parsed. No global service installation. Use a stub only for deterministic error tests.

Before running any generated code, prove isolation with harmless fixtures. Use a disposable directory, a read-only interpreter and inputs, no network, no home or secrets, bounded time, memory, processes and output. Check that attempts to change a protected fixture fail. Compare outputs outside the sandbox. Reuse this runner in P2.

Start with one fixed output file. Require a purpose, input example, expected output and at least one negative example. Generate a Python 3 standard-library script, plain-text usage and a sample. The host owns the test cases and process boundary. No downloads, pip, credentials, network, hardware control or modifications to the input. Run the script in the isolation boundary tested above. If unavailable, return an unexecuted proposal.

**Exit:** produce a CSV inventory reconciler and a second unseen utility such as a timestamped sensor-log summarizer. Test empty, malformed and duplicate inputs, quoted fields and a hand-calculated total. Verify independent output and unchanged inputs. Copy each artifact to a clean offline directory and run it with LAL stopped. Repeat once after reboot. Practical value comes from a tool that no longer needs inference.

### P1 · Make one answer that survives inspection

**Own** `src/research.ts`, `src/passages.ts`, the frozen corpus and tests. Reuse P0b model access. Use authored local documents so the first trial needs no live search. No additional services.

Make a tiny release history with an official change note, a newer correction, a stale tutorial, a mirror and a table containing two versions. Use invented version names and values to reduce memorization. Establish a human-readable answer key before inference. Include at least one question in Spanish.

1. First give the model the correct passage directly. The model returns short claims, each with an existing passage ID and exact supporting text. The host verifies span membership and renders the source. Inspect whether the quote supports the claim. An exact quote with the wrong conclusion fails.
2. Replace the direct passage with ranked excerpts from the corpus. Keep headings, publisher, version, date, section, table headers and location. Test a decisive fact near the end. Start with lexical ranking and adjacent context. Compare the retrieved result to the supplied-passage result.
3. Run paired variants. Remove the decisive sentence while retaining all keywords. Swap a number, reverse the condition, change the date, and duplicate a source under another URL. Require the relevant answer to change, become qualified or disappear. A mirror supplies no extra corroboration.
4. Render the answer, short cited passages and gaps as a static local result. English and Spanish answers may paraphrase the same evidence. Preserve the source language in the quote.

**Exit:** answerable, missing-evidence, contradiction and Spanish cases pass twice with the actual local model. No invented references. Opening the saved artifact after shutdown reveals the source and supporting text. If synthesis fails, retain a correctly labeled evidence-only result for diagnosis. It does not count as an answer.

### P2a · Connect local sources to the tested answer path

Replace the P1 test corpus with P0a results. Keep source selection available without inference. Send only selected passages to the model. Persist an offline locator containing the collection ID, edition or digest, entry path or PDF page, heading and excerpt. Do not silently relink an old answer to a new edition. Show stale, missing and conflicting evidence. Treat model recollection as unsourced. For high-consequence questions, open authoritative local references first and never invent missing steps, values or current conditions.

**Exit:** from the 20-question pack, include multiple-source, missing, obsolete and Spanish cases. For each answerable question record whether the needed source is available, whether the right passage appears among the top five, and whether the answer follows it. A missing document is a collection failure. A missed passage is a retrieval failure. Neither is corrected by installing another model.

### P2b · Make one patch with one local model

**Own** the patch path in `src/work.ts`, the first patch fixture and its tests. Reuse P0b runtime and isolation. Keep the first iteration focused on a working CLI demonstration. No UI, networking beyond loopback, generalized fixture framework or model downloads.

1. Build a dependency-free Node fixture with a rolling-window function. Use the known case as a **development** example. The prompt specifies inclusive endpoints, no mutation, invalid options including null must throw RangeError, and ignored invalid samples. The verifier lives outside the editable copy. Prove original fails for behavior, a valid solution passes, and a plausible off-by-one solution fails. A second valid implementation must also pass.
2. Supply the relevant function, failing assertion and requirement directly. Request one replacement block. The program owns the original path and span. Reject unknown IDs, oversized replacements and stale source hashes. Materialize a candidate in an isolated copy, run the independent checks, and save a unified diff plus before/after results. Never edit the source checkout. For P2b exercise only the supplied fixture and a fixed verifier, with no arbitrary repo commands. Use a disposable file tree and isolated subprocess with no network, owner home, arbitrary host mounts or inherited secrets. Enforce time, output and resource bounds. If isolation cannot be established, return a proposal without executing candidate code.
3. Run the window case cold and warm. Repeat on a fresh small bug prepared independently before the first trial, such as incorrectly including an expired item at a cutoff. Keep the hidden behavior checks outside the prompt. This second case is a development test, separate from the release pack. Test one cold and one warm attempt, with at most one repair from visible check feedback. Do not feed hidden failures back into that evaluation.

**Required evidence layout.** Under the private v2 run root, use one directory per attempt with `result.json`, `candidate.diff` when applicable, and `checks.json` containing the fixture digest, exact check identity, observed exit codes, failed assertion and final tree hash. Save short redacted diagnostics for failures. The verifier must fail if the candidate is replaced with the original or the command returns zero without exercising the required behavior. Test a fake printed success followed by a nonzero exit. Include an invocation that rechecks the diff on a fresh fixture copy without another model call.

**Exit:** both cases produce independently passing patches through the CLI on both attempts, original hashes unchanged. A deliberately broken final edit loses its verified status. A missing engine, denied isolation or failed check shows a specific failure. Save all attempts, including timeouts. If the stock model fails with the right function already supplied, compare installed FrogNano and modified 9B on the same inputs before adding any search.

### P2c · Find the right code and prove a useful day-to-day task

**Own** `src/work.ts`, a scoped workspace/check runner and tests. Keep the output format from P2b. The first open question is whether a small model can locate the cause outside a supplied function.

- Select context in this order: failing test or stack frame, referenced symbols, nearby implementation, callers and related tests. Start with literal search and a compact file map. Offer up to five candidate blocks and one request for more context. Exclude ignored/generated files, secrets, binaries and external symlink targets. Log selected block IDs and sizes. Track whether the known relevant code was included.
- Start with one change in one file. Allow at most two files after one-file trials pass. Each proposed edit references a stable span and base hash. Reject overlap and ambiguity. Show a diagnosis and patch without mutating the owner tree. No automatic commits, dependency installs or patch application.
- Use a disposable snapshot including approved dirty input files. Keep protected tests, manifests, scripts and hidden checks outside the worker's authority. Treat project checks as untrusted executable code. Run inside the tested isolation boundary. Run the same trusted command definition against the original and final tree. Record real status, timeout, outputs and file digests. A changed tree invalidates earlier evidence. Infrastructure errors, skipped checks, baseline failures unrelated to the request or a missing reproducer never qualify as verified.
- Add real tasks in increasing order: diagnose a misleading stack trace, correct units in a parser, repair a typed transformation, then reconcile a CSV using a stated deduplication rule. For CSV, preserve the original, independently parse the result, check stable order, quoted delimiters, rejected rows and count reconciliation. Prefer a deterministic transformation when it suffices. Do not create a new product mode for it.
- Add a TypeScript fixture in an isolated dependency root with explicit types. Run it under both a clean and deliberately polluted parent. Never link v1 dependencies. A broken baseline fixture is a grader error. Test valid alternative fixes and a tampered check script. Do not loosen tests to get a higher score.

**Exit:** CLI reproduces, locates and verifies one previously unseen real project fix without being given the file. It correctly diagnoses one task where no change is warranted. CSV output passes its independent checker. On ambiguity, denial, time budget exhaustion or faulty diagnosis it stops and preserves useful evidence. Start with six minutes per patch, one additional context request and one repair. If failures cluster in localization, test retrieval in §5 before changing the model.

### P3 · Prove an outage from cold start

Use the CLI for this drill and repeat it with the packaged version in P4. Prepare offline assets while power and connectivity are available. Keep the pinned v2 executable, runtime libraries, GGUF, Python interpreter, readers, manuals, checksums and recovery steps self-contained. No package manager, online activation, time server, CDN, hosted fonts, remote account, remote DNS, Docker pull or model download may be necessary at run time. Include a plain file index usable with a generic reader.

| Test | Required observation |
|---|---|
| Cold offline boot with cached responses removed | Start without external traffic, search a real ZIM, inspect a manual, answer from local passages and create a checked utility. Record boot-to-result time. Use isolated test networking first, then a planned offline reboot without disrupting unrelated services. |
| GPU unavailable or power constrained | Direct search and source opening work without loading a model. Test a bounded CPU call separately. Keep CPU inference only if measured energy and latency justify it. A CPU may use more total energy when slower. |
| Main collection absent or index damaged | Essential originals remain readable. Report the missing source. Recover from a separate copy or rebuild just the small derived index. |
| Interrupted job or archive update | Simulate process termination in a disposable environment. Last verified archive and results survive. Never cut power to a live filesystem for the test. |
| Desktop off | On an independently powered device, open the essentials offline and locate a critical reference without LAL. Record as unverified until actually demonstrated. |
| Untrusted connectivity returns | Remain offline until explicitly asked. Never auto-join through LAL, disable connection safeguards or upload local context. Confirm source freshness before promoting an update. |

**Power budget:** measure whole-system watt-hours at the wall including disk, display and startup for ten lookups, one answer, one generated tool and idle time. Track cold versus warm. Available energy for LAL = usable delivered battery energy plus actual generation over the interval minus essential loads and reserve. Budget tasks using measured Wh per completed job. Do not infer autonomy from GPU ratings or panel nameplate wattage. With little power use the reader, batch expensive generations when supply is sufficient, and stop the model process when finished. Never require an always-on GPU server.

**Exit:** show the first four tests and connection behavior on real hardware. Distinguish measured desktop readiness from independent-device readiness. No solar endurance claim without a measured load and actual storage/generation data.

### P4 · Make it usable, then stop expanding

**Own** CLI packaging, one local Research page and lifecycle tests. Expose the same application functions used by the CLI. Research gets one question box, progress, stop, answer and expandable citations. No coding or command endpoint. Bind to loopback, validate browser origins, use a private session token, escape source content and do not load remote assets automatically. Keep Work terminal-only. No dashboard, account system or model laboratory.

Ensure a stopped job cannot later overwrite a result. Cancel requests and owned processes, release GPU access and offer the last saved evidence. A second invocation waits with a clear message or returns busy. After restart, mark an unfinished run interrupted. Opening a result never reruns the task. Surface model identity and elapsed time on demand. Recheck all earlier cases through the packaged CLI and the Research cases through the actual page.

**Exit:** owner can start either job without touching settings, inspect what happened, interrupt it and reopen its artifact. Browser refresh, two competing requests, missing model, offline search, unavailable sandbox, stale diff and disk-write failure all behave predictably. A v1 checkout change or dependency on v1's application server fails this packet.
### P5 · Optional online research after the offline release

**Own** `src/search.ts`, `src/read.ts`, `src/research.ts` and frozen provider responses. No browser agent. No access to Work's project files, shell or credentials.

1. Start with a supplied public URL. Then add one free search source. Probe the local SearXNG JSON endpoint with a real query if available. Configuration alone does not establish availability. If unavailable, use a tested free provider with a structured result or report the missing dependency. Add a second provider only after demonstrating a repeatable gap. Distinguish no hits, blocked requests, timeouts, malformed responses and unreadable pages. Never silently switch to a paid endpoint.
2. Send short public queries derived from the question. Show them in the result. Do not send histories, personal files or private project identifiers. Restrict fetches to public HTTP(S) destinations. Validate resolved addresses on each hop and ensure the connection uses the validated destination. Enforce redirect, time, response size and type limits. Treat page text as data. No scripts, browser interaction, external actions or model-directed arbitrary requests.
3. Read primary sources first when the subject is their own release, policy or dataset. For contested claims seek independent reporting. Capture requested and final URL, publisher, retrieval time, publication or update date when known, heading, exact excerpt, location and content digest. Keep limited local excerpts. Preserve short table entries. Group mirrors and syndicated reports by underlying source. Search snippets never count as support.
4. Start with two queries, up to eight unique pages, three concurrent fetches and serial inference. For each requested fact record supported, contradicted or missing. Permit one focused follow-up search round of up to two queries only if a material gap remains. Stop early on sufficient evidence. Never fill a quota. Initial warm budget is three minutes.
5. Generate short claims against selected evidence. Reject missing IDs, absent spans and inconsistent quantities, dates, units or versions. Label inferences separately and retain evidence on both sides of a conflict. For unsupported paraphrases fall back to attributed excerpts or explicitly report uncertainty. Avoid a second free-form rewrite after validation. A citation means the passage is inspectable. Only a separate audit establishes semantic correctness.

**Exit:** four live questions across two days, including a Spanish question, a version comparison, a disagreement and an inaccessible source with a useful alternative. At least three useful answers, no unsupported central conclusion. Repeat offline using captured permitted fixtures. A disconnected provider produces a truthful gap. If search fails but direct URLs work, retain direct-source research and fix discovery independently.

## 5. Research that changes an implementation decision

These papers motivate experiments. Their benchmark scores do not predict performance on this machine. The strongest simplification is to separate **finding the right information** from **using it correctly**. Replay each development failure as a controlled pair with the same model and budget, once with the needed code or passage supplied and once with the normal selector. Use private expected inputs only for diagnosis on development cases. Never reveal release answers.

| Observed result | Next action | What to avoid |
|---|---|---|
| Supplied context passes, ordinary retrieval fails | Inspect what was missing. Fix source quality, symbol selection, table parsing or passage boundaries. | Switching the writer first |
| Both fail with valid inputs | Remove distractions. Inspect template, truncation and output format. Compare one challenger on the same inputs. | Adding more search calls or a larger index |
| Answer survives removal of its only support | Reject that claim. Test the missing-evidence pair and the citation binding. | Treating apparent confidence or word overlap as support |
| Candidate works manually but fails the grader | Test two independent correct solutions and an intentionally wrong one. Repair the fixture if needed and invalidate affected comparisons. | Counting a setup defect as a model failure |
| Correct but too slow | Separate launch, prefill, decoding, retrieval and checks. Reduce the largest cost first. | More parallel models on one GPU |

### Experiments in priority order

1. **Use a fixed repair sequence.** [Agentless](https://arxiv.org/abs/2407.01489) evaluates localization, repair and validation with program-managed control. [To Diff or Not to Diff?](https://arxiv.org/abs/2604.27296) studies structure-aware rewrites and the fragility of raw diff generation. P2b takes the simpler idea of replacing an identified block. If blocks truncate or over-edit, compare against exact unique text replacement on the same failures. The paper's trained adaptive method is outside scope. Keep one edit format.
2. **Prove evidence sufficiency by removing information.** [Sufficient Context](https://arxiv.org/abs/2411.06037) distinguishes missing context from failure to use it. [Relevance Is Not Sufficient Evidence](https://arxiv.org/abs/2609.37469) tests near-matched evidence gaps. Use paired removals and swaps from P1. A prompt asking the model to be careful cannot substitute for this test. No separate classifier initially.
3. **Make every fact independently inspectable.** [Verified quotes](https://arxiv.org/abs/2203.11147) motivates showing the underlying text. [Evidence-based generation](https://arxiv.org/abs/2610.26951) distinguishes finding one relevant passage from finding all evidence needed. Test multi-part questions with one missing link. Preserve document identity and neighboring context. Measure complete evidence coverage as well as answer accuracy. Do not copy the papers' training infrastructure.
4. **Treat repository search as a measurable bottleneck.** [How Do Small Coding Agents Use Code Graphs and Embeddings?](https://arxiv.org/abs/2610.33958) found embedding search more useful than graph infrastructure for the tested localization tasks. Only if lexical search repeatedly misses synonyms, compare a local CPU embedding ranker on the same candidate blocks. Keep it only if more end-to-end fixes pass within budget. Avoid graph services and permanent indexing until needed.
5. **Test the evaluator itself.** [Spec-Test Coverage Gap](https://arxiv.org/abs/2611.31839) examines tests that demand unspecified implementation details. Map every hidden assertion to a stated requirement. Protect checks from edits and reject accidental constraints. Correct alternatives should pass. Do not import the paper's paid judging setup.
6. **Replay search before paying the latency of live trials.** [DR Tulu 2](https://arxiv.org/abs/2612.02821) studies simulated research environments. Reuse the principle for reproducible evaluation with a small frozen collection. Live pages still decide usability. No synthetic training pipeline, separate research swarm or automatic data generation.

**Admission rule for an experiment.** First record the repeated failure and the cheapest competing explanation. Change one variable. For an optional component require two additional distinct development cases solved, or a 20% median time reduction at equal correctness on paired runs, with no new integrity failure. Remove the losing implementation. Small samples guide product decisions, not statistical claims. Mandatory correctness fixes still require their specific regression test regardless of speed.

## 6. Model and runtime decisions

**Use one model until evidence justifies a second.** The same question with the same GGUF can behave differently under a different template, runtime, quantization or context. Record those before drawing conclusions.

| Order | Candidate | Why it is worth a trial | What would disqualify it |
|---|---|---|---|
| 1 | Installed stock Qwen3.5 4B | Clean baseline already available. Compare with installed FrogNano 4B and modified Fable Heretic 9B only on a frozen target task. | Cannot use correct supplied context, repeated invalid edits or weak evidence fidelity |
| 2 · Work | Installed [MiMo V2.6 Distill Qwen 9B](https://huggingface.co/XiaomiMiMo/MiMo-V2.6-Distill-Qwen-9B) | Test bounded editing first. The old native tool issue may be irrelevant to structured block replacement. [Upstream report](https://github.com/ggml-org/llama.cpp/issues/29319) references b11102 and [the merged change](https://github.com/ggml-org/llama.cpp/pull/29257). | Incompatible template, unreliable structured output or offload cost exceeding the job budget. Test a newer pinned Vulkan build separately only on reproduced incompatibility. |
| 2 · Research | [Ai2 DR-Tulu2-4B](https://huggingface.co/allenai/DR-Tulu2-4B), December 2026. [Community Q4_K_M](https://huggingface.co/bartowski/allenai_DR-Tulu2-4B-GGUF) is 2.74 GB. | First specialist to investigate if search decisions are weak. Compare targeted follow-up queries using the existing read-only search and page reader. | Trained for an extended tool loop with modified chat template, 128K context and up to 150 calls. A capped local test is an adaptation. If it needs another agent stack or excessive calls, park it. |
| 3 | [Granite 4.2 8B](https://huggingface.co/ibm-granite/granite-4.2-8b), [official 5.58 GB Q4_K_M](https://huggingface.co/ibm-granite/granite-4.2-8b-GGUF) | Generalist alternative if paired tests expose reading, bilingual synthesis or structured-edit failures. Check its own reasoning controls. | Cannot clear both jobs or improve the failing one within host limits |
| Conditional control | [Stock Qwen3.5 9B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF), 5.84 GB | Required only to claim a win over stock 9B. No such claim is justified today. | Defer if disk, staging or rollback margin is insufficient |

Do not choose [Qwen4 35B-A3B](https://huggingface.co/blog/qwen4) because the active parameter count looks small. Total resident weights and host memory matter. GGUF file size alone does not prove fit. Test one candidate at a time and retain at least 10 GiB free after staging. No downloads before the relevant baseline. Check publisher, license, revision and file hash. Never overwrite the installed binary, template or weights.

Measure one cold and two warm invocations, including peak VRAM, resident system memory, swap change, actual context, offloaded layers, time to first token and total time. Stop on device loss or sustained swap pressure. Compare 32K only after a recorded useful truncation. Compare models on the same fixtures with identical job budgets. Recheck the control when changing binaries. A specialist must clear a gate the default misses or meet the admission rule. Maximum one model per job, no model changes within a run. No benchmark-driven auto-router.

## 7. Release decision

Run the Practical and Research packs with external traffic denied. Record attempted outbound connections. Any external request from LAL fails the offline gate. Before tuning, reserve the cases below outside the development fixtures. Use sanitized real work where possible. If genuine snapshots are unavailable, label the result a fixture pilot and withhold broad daily-use claims. Freeze case prompts, required behaviors, independent checks, permitted edits, fixture hashes and budgets before evaluating the finalist. Existing development tasks are permanently excluded. A failed blind pack becomes regression material. Replace exposed cases before the next independent claim.

| Pack | Cases and repeats | Proposed minimum |
|---|---|---|
| Practical | 12 distinct tasks, twice each. Three diagnoses, three small fixes, three standalone utility creations and three data transformations. Include at least four real project snapshots. | Per class at least 5/6 correct and no case missed twice. Zero false verification, unauthorized changes or protected-file changes. Median warm patch within six minutes. |
| Research | 8 distinct questions, twice each. Two official version/date questions, two contested comparisons, two multi-source questions, one unanswerable and one false premise. Include Spanish, a short table and a late-page fact. | At least 14/16 acceptable, both unanswerable runs abstain, all central conclusions supported, zero invented links, at least 95% of material factual claims supported and 90% of required answer points covered across answerable cases. Median warm answer within three minutes. |
| Live | Optional P5 only. Four fresh public questions on two days. Test installed practical classes offline in P3. | At least three useful web answers, no unsupported central claim. Every advertised practical demo passes. Test interruption and recovery again. |

A correct diagnosis requires a reproducible observation and accurate causal location. A proposed patch is useful but earns no fix credit. Count a refusal on an answerable question as a miss. For research, mark each material claim supported, contradicted or unsupported against its linked text. Missing citations count as unsupported. Score required answer points independently so terse evasions cannot win. Have a reviewer inspect the blind answers without seeing model names. If no independent review has occurred, report mechanical scores only and keep release status provisional. Never grade semantics solely with the generating model.

**Ship by capability.** Any false verification, unauthorized side effect, cross-job data leak or fabricated citation blocks the affected capability. If coding fails but diagnosis and transformations pass, ship those and keep patch generation explicitly experimental. If evidence collection passes but synthesis fails, expose excerpts with open questions and withhold the answered label. Two failed correction attempts on the same bottleneck trigger a scope review. Add no workflow to conceal a weak baseline.

### Cutover and rollback

Keep the v2 command separate until qualification. Before replacing a launcher or retiring v1, verify an independent backup and restore of unique data, consistent SQLite snapshots, granted workspaces, local configuration and irreplaceable adapters. The existing backup script omits roots and binary formats. Inventory references to v1 weights and libraries. Prove v2 works from an independent pinned runtime location before retiring that directory. Switch only an approved entrypoint, record its previous target and demonstrate reversal. No deletion, data migration, service replacement or public exposure is authorized by this plan.

### Implementation handoff

Start a fresh implementation thread with this document and **P0a only**. The executor owns one packet at a time. Use a separate v2 workspace, keep the v1 tree untouched and record any permission or hardware blocker precisely. Do not replan the product, delegate to more agents, install a model catalog, add a framework, change the grader to accept a candidate or mark later packets complete.

For every packet return the v2 revision, changed paths, exact entrypoint and test commands, fixture and model identities, before/after results including failures, timing, artifact paths, remaining limitations and rollback. Store the evidence with the run. A passing unit suite alone cannot close a packet. The first review should open an actual offline article and a manual, repeat the searches without inference, verify the essentials fallback, and see the original tree unchanged.
