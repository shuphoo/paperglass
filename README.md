<p align="center">
  <img src="docs/img/intro.png" alt="Paperglass welcome screen: a frosted glass card over a colourful backdrop" width="820">
</p>

<h1 align="center">Paperglass</h1>

<p align="center"><b>Drop in a research paper. Get back an interactive, narrated course that takes you from the basics to what the paper actually does.</b></p>

Paperglass reads a paper with a small team of AI agents and turns it into a slide deck you can play with: every concept gets a plain explanation, the equation typeset with each symbol named, and an animated figure with sliders. A narrator can read each slide aloud while the figure plays in step with the words, and you can record any figure as a video.

It runs on your own computer, in a small glass-style window, with the model you choose.

<p align="center">
  <img src="docs/img/home.png" alt="Paperglass home screen: drop a paper, choose your level, build a course" width="720">
</p>

<p align="center">
  <img src="docs/img/slide.png" alt="A Paperglass slide: explanation, equation, an animated vector field with a slider, and the voice controls" width="720">
</p>

## Install

Paperglass needs Python 3.9 or newer and a Chromium-family browser (Edge, Chrome or Brave) for its window.

```bash
pip install "git+https://github.com/shuphoo/paperglass"
```

To use Claude as the model, install the Claude extra instead:

```bash
pip install "paperglass[claude] @ git+https://github.com/shuphoo/paperglass"
```

The core package has no dependencies. No admin rights are needed.

## Run

```bash
paperglass
```

If your shell says the command is not found, the scripts folder is not on your PATH. This always works:

```bash
python -m paperglass
```

A window opens. The first time, it asks which model should write your courses. After that:

1. Drop a PDF (or paste text).
2. Pick your starting level and anything you already know.
3. Press **Build my course** and watch the agents work. A build takes a few minutes.

**Open the example deck** works without any model, so you can try the figures and the voice controls straight away.

Useful options:

| Option | What it does |
|---|---|
| `--size 1180x800` | Window size |
| `--browser` | Open in a normal browser tab instead of the app window |
| `--port 8737` | Local port (a free one is picked if it is taken) |
| `--no-open` | Start the server only and print its address |

## Choose a model

Open **Settings** in the window, or set environment variables before starting.

| Provider | In Settings | Or with environment variables |
|---|---|---|
| **Claude** | Provider "Claude", paste your API key. Model defaults to `claude-opus-5-5`. | `ANTHROPIC_API_KEY` |
| **OpenAI** | Provider "OpenAI-compatible", paste your key, type a model name. | `OPENAI_API_KEY`, `PAPERGLASS_MODEL` |
| **Ollama, LM Studio (local)** | Provider "OpenAI-compatible", server address `http://localhost:11434/v1`, no key, type the model name. | `PAPERGLASS_PROVIDER=openai`, `OPENAI_BASE_URL`, `PAPERGLASS_MODEL` |
| **OpenRouter and others** | Provider "OpenAI-compatible", their server address and key. | same as above |

A build sends the paper's text (up to 150,000 characters) to the model about 6 to 14 times, so it costs real money on paid APIs. Small local models with short context windows will struggle with full papers.

With Claude, Paperglass turns on Anthropic's server-side fallback, so a request that one model declines is retried on another model automatically.

## Voice

Every slide has four buttons: **Play**, **Pause**, **Mute** and **Record**.

- **Play** has a narrator agent write a short spoken explanation for the slide, then reads it aloud. The figure already exists; the narration is written to follow it. Each line is tied to a moment on the figure's timeline, so the animation plays the matching stretch while the line is spoken, and sliders move when the narrator mentions them.
- **Go deeper**, **Explain simpler** and **Better illustration** rewrite the slide. The narration is rewritten to match and carries on playing.
- **Mute** keeps the captions and the synced animation, without sound.
- **Record** saves a 1280×720 video of the figure with the slide title and captions.

Three kinds of voice are available:

| Voice | Setup | In recordings |
|---|---|---|
| **Built-in narrator** (default) | Nothing. The first Play installs the open [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) speech model: one download of about 205 MB, then it runs offline on your computer. Six British voices. | Voice and captions |
| **ElevenLabs** | Optional. Add your ElevenLabs API key and a voice name in Settings (default `Rowan`). The voice must be in your ElevenLabs voice library. | Voice and captions |
| **Your browser's voices** | Nothing. A fallback if the narrator cannot be installed. | Captions only, no sound |

The built-in narrator needs no key and costs nothing. It makes speech at roughly the speed of talking on a laptop processor, so the first time a slide is read there is a short wait before it starts and there can be pauses between lines. Spoken lines are cached on disk, so a replay starts at once, and an ElevenLabs line you have heard is not paid for again. The narrator needs Python 3.10 or newer.

## How it works

```
PDF ──> Reader ──> Teachers (in parallel) ──┐
                   Guide                    ├──> figure checks ──> repair ──> your course
                   Skeptic                  ┘
```

- **Reader** maps the paper: the claim, the method steps, the equations, the numbers, the terms, and the concepts you need first.
- **Teachers** each take a few concepts and write slides with an equation and a figure.
- **Guide** walks through the paper itself, using only numbers that are in the text.
- **Skeptic** lists what to doubt, writes a self-test and suggests what to read next.

Agents never write code that runs on your machine. A figure is a small JSON description (shapes, motion formulas, sliders) that Paperglass draws with its own fixed renderer. Before a figure is shown, the page dry-runs it; figures that fail go back to a repair agent once.

## Where things live

Everything stays in one folder, `~/.paperglass` (set `PAPERGLASS_HOME` to move it):

| Path | Contents |
|---|---|
| `config.json` | Your settings, including API keys, as plain text |
| `courses/` | Your saved courses |
| `audio/` | Cached narration audio |
| `narrator/` | The built-in narrator's voice model |
| `window/` | The app window's browser profile |

The server listens on `127.0.0.1` only, checks the request's host, and requires a token that is created fresh on every start. Your paper's text goes to the model provider you chose and nowhere else. The page loads MathJax, pdf.js and two fonts from public CDNs, so it needs an internet connection.

## Limits

- Figures are 2D and follow formulas of time. They illustrate ideas; they are not simulations of the paper's experiments.
- The automatic check catches figures that are broken, not figures that are dull or misleading. Slides marked "generated" deserve a critical eye.
- Equations are rebuilt from PDF text, which is often garbled. Rebuilt equations are flagged; check them against the paper.
- Only the first 150,000 characters of a paper are used.
- The window is a frosted-glass design inside a normal app window. It does not show your desktop through it.

## Status

Version 0.1.0. What has been checked: the server tests pass, and the home screen, settings sheet and example slides render correctly in Edge. The built-in narrator has been run through the local server on one Windows laptop. What has not been run end to end yet: a full course build against a real model API, and ElevenLabs narration. Expect rough edges there, and please open an issue with what you see.

## Development

```bash
git clone https://github.com/shuphoo/paperglass
cd paperglass
pip install -e .
python -m unittest discover -s tests
```

The whole interface is one file, `src/paperglass/static/index.html`. The server is standard-library Python in `src/paperglass/`. Opening the app at `http://127.0.0.1:8737/#example-4` jumps straight to slide 4 of the example deck, which is handy when working on figures.

## License

MIT. See [LICENSE](LICENSE).
