# How LAL is built

LAL is small on purpose. Others already make the parts that are hard, and LAL joins them: [Ollama](https://github.com/ollama/ollama) runs the models, [Hugging Face](https://huggingface.co) has them, a browser that is on the computer already shows the window. LAL's own is what lies between: does a model fit, is it good at what *you* need, and one place for all of it.

## One list of things

Everything that LAL can do stands in `src/lal/door.py`, by name. The window asks by name, and the command `lal` uses the same names, so both can do the same.

```
window (web/)  ──  server.py  ──┐
                                door.py ──  engine.py   Ollama: list, fetch, remove, talk
command `lal`  ──  words.py   ──┘           shop.py     models that are not here yet
                                            weights.py  the inside of a model
                                            talks.py    conversations
                                            lab.py      tests and results
                                            jobs.py     what takes a while
                                            air.py      installs and opens Air
                                            here.py     this computer, the settings, shortcuts
```

`DOES` holds what has one answer, `FLOWS` what comes in pieces. An error that the owner can do something about is a `Trouble` with a sentence for them.

## The window

Plain HTML, CSS and JavaScript in `src/lal/web`, without a build step. `link.js` is the only file that knows that there is a server. The drawing in `test/lal/window` puts a pretend LAL in its place, so the look can be worked on, and tested, without a model: `python test/lal/window/pack.py WHERE.html`.
`test/lal/window/walk.mjs` then uses that page the way a person does: every control there and back, the mouse over everything, and every place frame by frame while other work runs. A page is drawn again only when something on it has changed, and never because a job elsewhere got further.

- `move.js` holds the one spring that everything moves with. Nothing moves when the computer asks for less motion.
- `inside.js` draws the weights of a model with WebGL, without a library. It draws only while something moves.
- `mark.js` turns the Markdown of a model into a page. Everything is made safe first and dressed afterwards, so a tag that a model writes never becomes one.
- The look: white, hairlines, figures that stand under one another. The line of the logo carries what you write, marks where you are, and is the tray that models have to fit into. No black outside of the logo: the darkest colour is `#2c332a`.
- The logo is in `parts.js`, as its maker drew it. The icon has two forms, `lal.ico` and `lal-dark.ico`; Windows shows the one that suits its own colours, and LAL looks at each start whether they have changed. LAL's own light and dark only change with the button.

### Why it is safe to have a server

Any web page in the browser can reach `127.0.0.1`. So the server listens there only, on another port each time, and answers only questions that carry a key which only LAL's own window was given, under its own host name. It serves the files of `web/` by name and nothing else. The page may load nothing from elsewhere.

LAL ends by itself three minutes after its last window was closed, or when the last download is done. A window that is open holds a line to it, so a browser that puts windows to sleep does not end LAL.

One limit: on Linux, other people who are logged in to the same computer can read the key in the list of running programs.

## Which models

Those that Ollama has on this computer and that can talk. Left out are models that only turn text into numbers for searching, and those that Ollama runs on its own computers, because what is said to LAL stays here. When nobody has chosen one, the one with the most parameters that fits answers.

### The inside of a model

`weights.py` reads the head of the GGUF file that Ollama keeps, finds the layers, and takes ten samples for each block of the drawing: one block is a sixteenth of a usual layer, and as high as the root mean square of its weights. The file is only read. It takes about a second, and the result is kept until the file changes. Strong weights are not better ones: the drawing shows how a model is built, not how good it is.

## Does it fit?

```
memory needed = size of the file + conversation + 0.6 GB for the engine
conversation  = tokens × KB for each token, read from how the model is built
```

*Fits* is under three quarters of what the owner allows for models, *tight* is under all of it. The same sum stands in `engine.py` and in `web/door.js`; a test watches that they stay the same.

## Long conversations

A model reads only as much as the length that the owner set. When a conversation passes three quarters of it, the oldest questions and their answers are left out, down to half. So Ollama does not have to read everything again at each question. The window says how many the model no longer sees; the file keeps all of them. Lengths are estimated from the text, because no tokenizer is included.

## The lab

A test is a question and conditions on the answer: a number or words that must be in it, `without:` words that must not, `at most 40 words`. No model judges another one, so the same answer always gets the same result.

Each test runs three times, because a model does not always answer the same. Two of three count as passed. What the model writes meanwhile stands in the job at once, so the window can show it. Results belong to a fingerprint of the test: when the test changes, they no longer count, and only what is missing runs again.

When one model fails to run, the others go on, and the job says at the end what went wrong.

A few tests can mislead. So the lab shows the range in which the true value lies (Wilson, 95 %), and compares two models only on the tests that both ran (sign test). Above p = 0.05 it says that they are too close to call.

## Files

Everything of the owner lies in `%LOCALAPPDATA%\LAL` (Linux: `~/.local/share/lal`): `settings.json`, `chats/`, `tests.json`, `results.json`, `speeds.json`. All are plain JSON. A file is written beside the old one, flushed to the disk, and then takes its place, so a crash never leaves half of one. A file that cannot be read is put aside as `… damaged DATE.json` and never written over.

Two windows and the command can work at the same time: a lock file guards each change of the settings and tests, and another one the start, so that two quick clicks open one LAL.

## Not in 1.0

- **Training.** The tests come first, because only they can say whether a trained model got better. [Unsloth](https://github.com/unslothai/unsloth) is the candidate. Its core is Apache-2.0, its window and command are AGPL-3.0. Tests must never be used for training.
- **Work in folders and with code.** [pi](https://github.com/earendil-works/pi) (MIT) is the candidate. It asks nobody before it runs a command, so LAL needs a gate for that first.
- **macOS.** LAL itself uses nothing that is missing there, but nobody has tried it, and Air works only in part.
