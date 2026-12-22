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

## Quick start

1. Install [Python](https://www.python.org/downloads/) 3.10 or newer (on Windows, tick **Add python.exe to PATH** in the installer) and [Git](https://git-scm.com/downloads).
2. Open a terminal (PowerShell on Windows, Terminal on macOS) and run the install command below.
3. Run `paperglass`. A window opens with a welcome screen.
4. Press **Open the example deck** to try the figures and the voice without any key.
5. To build a course from your own paper, open **Settings** and add a model key (see [Choose a model](#choose-a-model)), then drop in a PDF.
6. For a good voice, add an ElevenLabs key in the same Settings sheet (see [Voice](#voice)). Highly recommended.

## Install

Paperglass needs Python 3.9 or newer (3.10 or newer for the offline narrator voice), Git, and a Chromium-family browser (Edge, Chrome or Brave) for its window. Windows already has Edge.

```bash
pip install "git+https://github.com/shuphoo/paperglass"
```

To use Claude as the model, install the Claude extra instead:

```bash
pip install "paperglass[claude] @ git+https://github.com/shuphoo/paperglass"
```

The core package has no dependencies. No admin rights are needed. If you skip the Claude extra and pick Claude in Settings later, Paperglass installs it for you when you press Save.

To update to the newest version, or to remove it:

```bash
pip install --upgrade --force-reinstall "git+https://github.com/shuphoo/paperglass"
pip uninstall paperglass
```

## Run

```bash
paperglass
```

If your shell says the command is not found, the scripts folder is not on your PATH. This always works:

```bash
python -m paperglass
```

A window opens. The first time, it asks which model should write your courses. After that:

1. Drop a PDF, paste a link, or paste the text. A link can be an arXiv page (`https://arxiv.org/abs/1707.06347`), a bare arXiv number (`1707.06347`), an OpenReview page, or the address of any PDF. Paperglass downloads the paper for you. On a company network that blocks downloads, save the PDF yourself and drop it in.
2. Pick your starting level and anything you already know.
3. Press **Build my course** and watch the agents work. A build takes a few minutes. The build screen shows the time so far, how long each agent took, and a rough estimate of the time left. The estimate starts as a guess and gets better after your first build, because Paperglass remembers how long each agent took on your computer and model.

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

Where to get a key:

- **Claude:** sign in at [console.anthropic.com](https://console.anthropic.com), add credit under Billing, then create a key under API Keys. It starts with `sk-ant-`. A Claude.ai chat subscription does not include API access; the API is billed separately.
- **OpenAI:** create a key at [platform.openai.com](https://platform.openai.com) under API keys.
- **Ollama:** install [Ollama](https://ollama.com), run `ollama pull <model>`, and use the settings in the table. No key and no cost, but see the note on small models below.

Paste the key into **Settings → API key** and press **Save**. The key is stored in `~/.paperglass/config.json` on your computer and is sent only to the provider you chose.

A build sends the paper's text (up to 300,000 characters) to the model about 7 to 15 times, so it costs real money on paid APIs. Small local models with short context windows will struggle with full papers.

With Claude, Paperglass turns on Anthropic's server-side fallback, so a request that one model declines is retried on another model automatically.

## Use it on your phone

Start Paperglass on your computer with one extra word:

```
paperglass --phone
```

Press the **Phone** button at the top of the window and scan the QR code with your phone's camera. The full app opens in the phone's browser: give it a paper or a link, build courses, play them with voice. Nothing is installed on the phone.

- **Same Wi-Fi.** The phone and the computer must be on the same network, and the computer must stay on with Paperglass running. The phone is a second screen for the app on your computer; courses, the model and the voice all stay there.
- **The first time on Windows,** a Windows Security box asks whether Python may be reached on your network. Choose **Allow** for private networks. If you never see it and the phone cannot connect, the firewall is blocking it; company laptops and company or guest Wi-Fi often do.
- **The link is the key.** Anyone on your Wi-Fi who has the link can use the app, and so your model credit, until you quit. Paperglass makes a new link each time it starts. The connection inside your Wi-Fi is not encrypted, so use this at home, not on a public network.
- **What the phone cannot do:** open Settings, see or change your keys, or use Share. Those stay on the computer.
- Without `--phone`, Paperglass accepts connections from your own computer only, as before.

## The paper's own words

Slides can carry one sentence quoted from the paper, shown under the heading **The paper's own words**. The agents are asked for the sentence a slide rests on most, and the app then searches the paper's text for it. A quote is shown only if it is found word for word; anything paraphrased, stitched together or invented is deleted before you see it. Line breaks, hyphenation and ligatures from the PDF are ignored in the comparison, and nothing else is.

What this does and does not tell you: a shown quote is really in the paper. It does not prove that the slide's explanation of it is right, and a slide without a quote is not wrong; the agent may simply have reworded the sentence, which gets the quote removed.

## Share a course

Every course under **Your courses** has a **Share** button. It saves the course as one file in your Downloads folder, named like `Paper-title.paperglass.html`, and on Windows and macOS opens the folder with the file selected. The message under the course list shows the full path. Send that file by email, chat or a shared drive.

- **Anyone can open it.** Double-click the file and it opens in a web browser: the slides, the equations, the figures with their sliders, and narration with the browser's own voice. The person needs no Paperglass, no Python and no API key, only an internet connection for the equations and fonts.
- **Paperglass users can keep it.** Press **Add a shared course** on the home screen (or drop the file on the paper box). The course joins your courses, and you can use your own voice and ask questions on its slides.
- **Narration is completed first.** Before the file is made, Share writes the narration for every slide that has none yet. That is one small model request per such slide, three at a time, so sharing a course you have not played can take a minute or two. Progress is shown under the course list.
- **What is inside the file.** The slides, the figures, the Reader's summary of the paper and the narration. The paper's own text and your keys are not included.
- **What a shared file cannot do.** It cannot build new courses or rewrite a slide, because it has no model. If narration could not be written for a slide when you shared, that slide is read out from its text instead. Opened in a browser, it has only the browser's voices.

## Voice

Every slide has four buttons: **Play**, **Pause**, **Mute** and **Record**.

- **Play** has a narrator agent write a short spoken explanation for the slide, then reads it aloud. The figure already exists; the narration is written to follow it. Each line is tied to a moment on the figure's timeline, so the animation plays the matching stretch while the line is spoken, and sliders move when the narrator mentions them.
- **Go deeper**, **Explain simpler** and **Better illustration** rewrite the slide. The narration is rewritten to match and carries on playing.
- **Mute** keeps the captions and the synced animation, without sound.
- **Record** saves a 1280×720 video of the figure with the slide title and captions.

Next to the buttons are two menus: the **voice** and the **speed** (0.8× to 1.5×, the pitch stays the same). Both are remembered.

> **Highly recommended: use an ElevenLabs voice.** It starts almost at once and sounds far more natural than the other options. Setup takes about five minutes and is described [below](#setting-up-an-elevenlabs-voice-recommended). Without it, Paperglass still works, but the voice is either slow to start or robotic.

Three kinds of voice are available:

| Voice | Setup | Speed and quality | In recordings |
|---|---|---|---|
| **ElevenLabs** (recommended) | An ElevenLabs account and API key, added in Settings. | Starts quickly, natural. | Voice and captions |
| **Your browser's voices** | Nothing. | Instant. Natural on computers whose browser offers online voices, robotic on others. | Captions only, no sound |
| **Offline narrator** | Nothing. The first Play installs the open [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) speech model: one download of about 205 MB, then it runs on your computer. Six British voices. Needs Python 3.10 or newer. | Natural, but slow: on a laptop it makes speech at about the speed of talking, so expect a wait before each slide starts and pauses between lines. | Voice and captions |

Without an ElevenLabs key, Paperglass picks a natural browser voice if your computer has one, and the offline narrator otherwise. You can change the voice in the menu on any slide.

Spoken lines are cached on disk, so a replay starts at once, and an ElevenLabs line you have heard is not paid for again.

### Setting up an ElevenLabs voice (recommended)

ElevenLabs has a free plan with a monthly allowance, which is enough to try a few courses.

1. Create an account at [elevenlabs.io](https://elevenlabs.io).
2. Open **Developers → API Keys** and create a key. Leave **Restrict Key** off, or if you restrict it, allow **Text to Speech** and set **Voices** to **Read**.
3. Copy the key when it is shown. It starts with `sk_` and is shown only once. The shorter "key ID" in the list is not the key.
4. In Paperglass, open **Settings**, paste it into **ElevenLabs API key**, type a **Voice name**, and press **Save**.
5. Open a slide. The voice appears at the top of the voice menu.

The voice name must match a voice in your ElevenLabs account (**Voices → My Voices**). On the free ElevenLabs plan, voices added from the Voice Library (such as Rowan) cannot be used through a key; ElevenLabs answers with error 402. Use one of ElevenLabs' own default voices instead, for example `George`, or upgrade the plan. ElevenLabs charges about one credit per character spoken, and the free plan has a monthly credit allowance, so check their pricing page for current numbers. Lines you have already heard are replayed from disk and cost nothing.

If something is wrong with the key or the voice name, Paperglass says why in a small message at the bottom of the window.

## If something goes wrong

| What you see | What to do |
|---|---|
| `paperglass` is not recognised | Run `python -m paperglass` instead. |
| `pip` is not recognised | Python is not on your PATH. Reinstall Python with **Add python.exe to PATH** ticked, or use `python -m pip install ...`. |
| `git` is not recognised during install | Install Git, close the terminal, open a new one and try again. |
| The window asks which model should write your courses | Open **Settings** and add a model key. |
| "Preparing the voice…" for a long time | The offline narrator is computing speech on your processor, and the first Play also downloads its voice (about 205 MB). Set up an ElevenLabs voice for a fast start, or plug in the charger and wait for the first line. |
| The ElevenLabs voice is missing from the menu | Read the message at the bottom of the window. The usual causes are a restricted key, the key ID pasted instead of the key, or a voice name that is not in your account. |
| "ElevenLabs returned an error (402)" | That voice is not available on your ElevenLabs plan. Change the voice name in Settings. |
| The page looks old after an update | Close the window and run `paperglass` again. |

## How it works

```
PDF ──> Reader ──> Teachers (in parallel) ──┐
                   Guide                    ├──> figure checks ──> repair ──> your course
                   Skeptic                  ┘
```

- **Reader** maps the paper: the claim, the method steps, the equations, the numbers, the terms, and the concepts you need first.
- **Teachers** each take a few concepts and write slides with an equation and a figure.
- **Guide** walks through the paper itself, using only numbers that are in the text. It is the biggest job, so it is split into two halves (method, then results) that are written at the same time.
- **Skeptic** lists what to doubt, writes a self-test and suggests what to read next.

The Reader goes first. After it, three agents work at a time, with the long jobs (both Guide halves and the Skeptic) started first.

Agents never write code that runs on your machine. A figure is a small JSON description (shapes, motion formulas, sliders) that Paperglass draws with its own fixed renderer. Before a figure is shown, the page dry-runs it; figures that fail go back to a repair agent once.

## Where things live

Everything stays in one folder, `~/.paperglass` (set `PAPERGLASS_HOME` to move it):

| Path | Contents |
|---|---|
| `config.json` | Your settings, including API keys, as plain text |
| `courses/` | Your saved courses |
| `audio/` | Cached narration audio |
| `narrator/` | The offline narrator's voice model |
| `window/` | The app window's browser profile |

The server listens on `127.0.0.1` only, checks the request's host, and requires a token that is created fresh on every start. Your paper's text goes to the model provider you chose and nowhere else. The page loads MathJax, pdf.js and two fonts from public CDNs, so it needs an internet connection.

## Limits

- Figures are 2D and follow formulas of time. They illustrate ideas; they are not simulations of the paper's experiments.
- The automatic check catches figures that are broken, not figures that are dull or misleading. Slides marked "generated" deserve a critical eye.
- Equations are rebuilt from PDF text, which is often garbled. Rebuilt equations are flagged; check them against the paper.
- Only the first 300,000 characters of a paper are used (about 50,000 words, roughly 100 pages). Longer papers lose their last pages, usually references and late appendices.
- The window is a frosted-glass design inside a normal app window. It does not show your desktop through it.

## Status

Version 0.1.0. What has been checked: the server tests pass, and the home screen, settings sheet and example slides render correctly in Edge. The built-in narrator has been run through the local server on one Windows laptop. What has not been confirmed end to end yet: a full course build against a real model API, ElevenLabs narration, sharing a course built by a real model (sharing was checked with a small hand-made course), the Pause button and speed menu with every kind of voice, and recording with sound. Expect rough edges there, and please open an issue with what you see.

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
