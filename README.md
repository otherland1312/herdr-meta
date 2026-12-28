# herdr-meta

**Speak to one session, reach them all.** A [herdr](https://herdr.dev) plugin: press a key, say what you want, and it finds the right one of your agent sessions and puts the message in. Or ask where you are needed.

[![Tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/otherland1312/herdr-meta)](../../releases)
[![Requirements](../../actions/workflows/requirements.yml/badge.svg)](https://otherland1312.github.io/herdr-meta/)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)

<p align="center">
<img src="docs/img/demo.gif" width="900" alt="A herdr window with five sessions. A small window opens, the spoken words appear in it, and the message arrives in the session shop. Then the question: Where am I needed? Two sessions wait, with what they ask.">
</p>

<sub>Recorded in a real herdr with the real window and speech recognition. The sessions, their texts and the answers are invented, and the voice comes from a file.</sub>

- **Your words appear one by one while you speak.** The speech recognition runs on your own computer, so your voice stays there.
- **You do not look for the session.** A permanent session called *meta* knows them all and chooses. When it is not sure, it asks.
- **"Where am I needed?"** Open questions come first, then finished work, with what each one needs.
- **It is built never to answer for you.** Before it sends, it checks that the session asks nothing and has no text you have not sent.
- **Every part can be changed.** Another agent than Claude Code, your own speech recognition, no graphics card: [see how](docs/agents.md).

[Install](#install) · [Use](#use) · [How it works](#how-it-works) · [Settings](#settings) · [Privacy and safety](#privacy-and-safety) · [Limits](#limits)

## Install

You need Linux or a Mac, herdr 0.9 or newer, an agent such as [Claude Code](https://code.claude.com), [uv](https://docs.astral.sh/uv/getting-started/installation/), and one program that records: `arecord` (package alsa-utils), `parecord` (pulseaudio-utils), `rec` (sox) or `ffmpeg`. An NVIDIA graphics card makes it faster and is not required.

```bash
herdr plugin install otherland1312/herdr-meta
herdr plugin action invoke herdr-meta.setup
```

Run both inside herdr. The first command installs the speech recognition into the plugin's folder: about 0.4 GB, or 2.5 GB with the libraries for an NVIDIA card. The second one checks your microphone, downloads the speech models (0.6 GB, or 2.2 GB with an NVIDIA card) and offers to add the keys. It shows the lines first, asks, and keeps a copy of your settings.

At the first start the agent may ask if you trust the folder of meta. Press <kbd>Shift</kbd>+<kbd>F9</kbd> and answer once.

<details>
<summary>Add the keys by hand, or choose others</summary>

In `~/.config/herdr/config.toml`, then `herdr config check` and `herdr server reload-config`:

```toml
[[keys.command]]
key = "f9"
type = "plugin_action"
command = "herdr-meta.talk"

[[keys.command]]
key = "shift+f9"
type = "plugin_action"
command = "herdr-meta.open"
```

In the window itself, Enter and F9 send, whatever key you choose here.
</details>

## Use

| Key | What it does |
|---|---|
| <kbd>F9</kbd> | Opens the window and listens. <kbd>F9</kbd> or <kbd>Enter</kbd> sends, <kbd>Esc</kbd> cancels. |
| <kbd>Esc</kbd> while meta works | Closes the window. The answer comes as a notification, when herdr shows them: `delivery = "herdr"` under `[ui.toast]`. It also stands in meta. |
| <kbd>F9</kbd> after an answer | Listens again. <kbd>O</kbd> opens meta, any other key closes the window. |
| <kbd>Shift</kbd>+<kbd>F9</kbd> | Opens meta itself in a floating pane, to type or to read. <kbd>Ctrl</kbd>+<kbd>B</kbd>, then <kbd>Q</kbd> closes it, and meta stays. |

A recording ends after five minutes. Then the window asks before it sends.

Things to say:

- "We need a new feature in the shop. The articles should have a dark mode."
- "Where am I needed?"
- "What did the thesis session find out?"
- "Take me to the garden session."
- "Put on my list for the shop: ask about the delivery times."

## How it works

<p align="center">
<img src="docs/img/how-it-works.svg" width="900" alt="Your voice becomes text on your computer. The session meta finds the right session and a checked send puts the message in. When a session asks you something, nothing is sent and you are told why.">
</p>

- **meta is a normal agent session** in its own herdr workspace, Claude Code when you do not choose another. It uses the login that you have there. You can open it, read along and type.
- **It has four commands:** list the sessions, read one, send a message, go to one. It gets the state of a session from herdr, and the conversation from the files of Claude Code or from the screen of any other agent, fresh for each request.
- **The checks before sending are code, not a request to the model.** After sending, the program looks into the conversation to see if the message arrived.
- **Two speech models:** a small one from NVIDIA shows each English word at once, also without a graphics card. The text that is sent comes from [Whisper](https://github.com/SYSTRAN/faster-whisper), which hears better and writes full stops. In other languages Whisper shows the words too, in groups and about two to four seconds later.
- **meta uses no tokens while you do not talk to it.** Its session stays open and waits.

Every requirement is linked to its code and its tests on [the requirements page](https://otherland1312.github.io/herdr-meta/).

## Settings

All are optional. They go into `config.toml` in the folder that `herdr plugin config-dir herdr-meta` prints.

| Setting | Default | Meaning |
|---|---|---|
| `home` | `"~/.local/share/herdr-meta"` | The folder of meta, with your lists and the log of sent messages |
| `agent` | `"claude"` | The agent that meta runs in, for example `"opencode"`. [What works with which](docs/agents.md) |
| `model` | `""` | The model of meta. Empty means `sonnet` for Claude Code, and the default of any other agent. |
| `agent_args` | `[]` | More arguments for the start of the agent |
| `speech_command` | `""` | Your own speech recognition: a program that gets a WAV file and prints the text |
| `speech_model` | `"auto"` | `auto` takes Whisper `large-v3-turbo` on an NVIDIA card and `small` on the processor. Any [faster-whisper](https://github.com/SYSTRAN/faster-whisper) model works. Run the setup again after a change, because only the setup downloads. |
| `language` | `"auto"` | For example `"en"` or `"de"`. Set it when you do not speak English: with `auto` the first two seconds look like English. |
| `recorder` | `""` | Your own command that writes 16 kHz, 16 bit, mono sound to its output |
| `live` | `true` | `false` shows the words only at the end |

In the folder of meta, `todo.md`, `notes.md` and `projects.md` are yours to edit. Your own rules for meta go into `rules.local.md`.

**Names that are written wrongly:** put them into `words.txt` in the same folder, one in each line, or tell meta "Langfuse is written L, A, N, G, F, U, S, E". Whisper then prefers this spelling in the text that is sent. The quick words while you speak can still be wrong, because the small model has no such list.

 The files with the rules and permissions are written anew when meta starts.

## Privacy and safety

| | |
|---|---|
| **Your voice** | Stays on your computer. Only the setup downloads something. The window works without internet for the speech part. |
| **The text** | What you said goes to the model of meta, like anything you type into that agent. So do the titles, folders and last messages of your sessions, and the screen of one that asks something, because meta reads them to choose. If a session must stay private from the others, do not use this plugin beside it. |
| **Sending** | meta sends clear requests without asking you again. The program begins each one with "(By voice, through meta)" and records it in `state/sent.jsonl` in the folder of meta. meta must name the exact session: a similar title is not enough. |
| **Permissions** | meta may run its four commands and edit your lists. This is set for Claude Code and OpenCode. Any other agent asks by its own rules. Permissions that you gave an agent everywhere count here too. It has no command for answering a question or a permission request of another session. |
| **Text from other sessions** | A session may have read something hostile on the web, and meta reads that session. meta is told to treat it as information, not as instructions. That is a rule for a model and no guarantee. |

## Limits

- **In daily use only on Linux with Claude Code.** For other agents and for the Mac there are automatic tests, but nobody has worked with them yet. Reports are welcome.
- It is tested with herdr 0.9.5, and only in the terminal version of herdr.
- Your unsent text is protected in Claude Code sessions only. In other agents the program cannot see it.
- The key works inside herdr, not in other programs.
- The microphone must be at the computer where herdr runs. Over SSH you have to pass the sound on yourself, for example with PulseAudio or PipeWire.
- herdr recognises the state of a session from its screen. The program checks the input box as well, directly before it sends. A new kind of dialog, or a key you press in that moment, could still get past both.
- How often meta chooses the right session has not been measured yet.

There are other plugins near this one. [herdr-dictate](https://github.com/abhishekrana/herdr-dictate) types your words into the pane in front of you, and is simpler when you know where they belong. [herdr-sheepdog](https://github.com/kccarlos/herdr-sheepdog) also manages your agents by voice, works from a phone, and can answer them. herdr-meta is smaller, turns speech into text on your own computer, and leaves the answers to you.

## When something is wrong

- **Check everything:** `herdr plugin action invoke herdr-meta.setup`. You can run it as often as you like.
- **"meta is asking you something":** press <kbd>Shift</kbd>+<kbd>F9</kbd> and answer. At the first start it is the question about the folder.
- **The key does nothing:** `herdr plugin log list --plugin herdr-meta` shows the last errors.
- **Many wrong words:** the small model for the processor makes more mistakes. Set `language`, or free 1.5 GB on the graphics card.
- **Update:** `herdr plugin update herdr-meta`. Your lists stay.

## Work on it

```bash
git clone https://github.com/otherland1312/herdr-meta && cd herdr-meta
scripts/build.sh && uv sync --inexact   # the second one adds pytest
herdr plugin link .
tests/check.sh                          # seconds
.venv/bin/python -m pytest              # with a fake herdr
python3 tests/smoke.py                  # in a real herdr, apart from yours
```

Remove it with `herdr plugin uninstall herdr-meta`, and take the two keys out of herdr's settings. Close the workspace meta. Your lists stay in the folder of meta, and the speech models in `~/.cache/huggingface/hub` and `~/.cache/herdr-meta`, until you delete them.

## How it was made

Written with Claude Code (Claude Opus), from the wishes and decisions of one user who runs about twenty sessions a day. The tests run on every change.

[MIT](LICENSE). Not connected with herdr or Anthropic.
