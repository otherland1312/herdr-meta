# herdr-meta

**Speak to one session, reach them all. A plugin for [herdr](https://herdr.dev): press a key and say what you want. It finds the right one of your agent sessions, puts the message in, and tells you where you are needed.**

[![Tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/otherland1312/herdr-meta)](../../releases)
[![Requirements](../../actions/workflows/requirements.yml/badge.svg)](https://otherland1312.github.io/herdr-meta/)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)

<p align="center">
<img src="docs/img/demo.gif" width="900" alt="A herdr window with five sessions. A small window opens, the spoken words appear in it, and the message arrives in the session shop. Then the question: Where am I needed? Two sessions wait, with what they ask. The key F10 goes to the first and then to the second.">
</p>

<sub>Recorded in a real herdr with the real window and speech recognition. The sessions, their texts and the answers are invented, and the voice comes from a file.</sub>

- **Word by word:** your words appear while you speak. The speech recognition runs on your own computer.
- **No searching:** a permanent session called *meta* knows all the others and chooses. When it is not sure, it asks you.
- **Where am I needed?** Open questions come first, then finished work, with what each one needs.
- **One after another:** <kbd>F10</kbd> takes you to the next session that waits for you, until you have seen them all.
- **Show me:** ask for a session, a file, a picture, a web page or a table, and it is on your screen.
- **Careful:** it is built never to answer a session's question for you. In Claude Code it also never writes into text you have not sent.
- **Modular:** the agent, the speech recognition, the microphone and the keys can each be changed without touching the rest.

[The problem](#the-problem) · [The idea](#the-idea) · [Install](#install) · [Use](#use) · [Make it yours](#make-it-yours) · [How it works](#how-it-works) · [Privacy and safety](#privacy-and-safety) · [Limits](#limits)

## The problem

With herdr you can run many coding agents side by side. Then you become the one who runs between them.

- **Finding the right one.** You have a thought about the shop. Which of the twelve sessions was the shop?
- **Losing your place.** You go there, type, come back, and have forgotten what you were doing.
- **Waiting without knowing.** One session has been asking for an hour if it may go on. Another is finished, and nobody has looked.
- **Lost ideas.** A thought that fits no open session is gone, because writing it down takes longer than having it.

## The idea

One session sits above all the others, and you speak to that one.

- **You say what, it works out where.** It looks at the titles, folders and last messages of your sessions, fresh for each request.
- **You stay where you are.** The window opens over your work and closes again.
- **Clear requests go out at once.** You are not asked to confirm. You see where the message went and what it says.
- **Unclear ones do not.** Then it asks one short question, or offers to put the thought on your list.
- **It passes things on and does not do the work.** The session that owns the project does that.

### Why not simply dictate?

Dictation types your words into the pane in front of you. When you are already in the right place, that is simpler and better, and [herdr-dictate](https://github.com/abhishekrana/herdr-dictate) does it. [herdr-sheepdog](https://github.com/kccarlos/herdr-sheepdog) also manages your agents by voice, works from a phone, and can answer them for you. herdr-meta is smaller, turns speech into text on your own computer, and leaves the answers to you.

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
key = "f10"
type = "plugin_action"
command = "herdr-meta.next"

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
| <kbd>F10</kbd> | Goes to the next session that waits for you. First those that ask something, then those that are finished, the longest wait first. An answered one drops out, a skipped one comes again at the end. |
| <kbd>Shift</kbd>+<kbd>F9</kbd> | Opens meta itself in a floating pane, to type or to read. <kbd>Ctrl</kbd>+<kbd>B</kbd>, then <kbd>Q</kbd> closes it, and meta stays. |

A recording ends after five minutes. Then the window asks before it sends.

| You say | What happens |
|---|---|
| "We need a new feature in the shop. The articles should have a dark mode." | The message goes to the session of the shop. You see where it went. |
| "Where am I needed?" | A list of the sessions that ask something or are finished, with what each one needs |
| "What did the thesis session find out?" | meta reads that session and answers in the window |
| "Take me through the open questions." | The first one is in front. <kbd>F10</kbd> goes on. |
| "Take me to the garden session." | herdr shows it |
| "Show me the plan that the shop session wrote." | The file stands in a pane over the others. <kbd>Q</kbd> closes it. |
| "Show me the memory." | The numbers and the biggest programs stand in the window. |
| "Show me the chart." | The picture opens on your desktop. PDF files, videos and web pages do too. |
| "Compare the three offers in a table." | A longer text gets its own pane |
| "Put on my list for the shop: ask about the delivery times." | It stands in `todo.md` |
| "Langfuse is written L, A, N, G, F, U, S, E." | The speech recognition knows the name from then on |

<p align="center">
<img src="docs/img/needed.png" width="620" alt="The window with the question Where am I needed? and the answer: two sessions wait for you, garden asks if it may delete old photos, thesis has finished chapter 3 and asks if it shall go on.">
</p>

## Make it yours

The parts do not know each other. You can change one and leave the rest.

| What you want | How | Code? |
|---|---|---|
| Run meta in another agent than Claude Code | `agent = "opencode"`, or any other that herdr can start | No |
| Send messages to other agents | Nothing to do. Every agent that herdr knows can get them. | No |
| Send with the message system of the agent instead of typing | `delivery = "message"`, for Claude Code and OpenCode | No |
| Use it without a graphics card | Nothing to do. It chooses a smaller speech model. | No |
| Use another speech recognition, for example whisper.cpp or a service | `speech_command`, any program that prints the text of a WAV file | No |
| Use another microphone or recorder | `recorder`, any program that writes sound to its output | No |
| Teach it names, for example of your projects | One name in each line of `words.txt`, or tell meta | No |
| Give meta your own rules | Write them in plain words in `rules.local.md` | A text file |
| Choose other keys | [In herdr's settings](#install) | No |
| Support one kind of agent fully | One Python file. [This guide](docs/agents.md) has an example of about ten lines. | One file |

[The guide](docs/agents.md) also says what works with which agent. Some checks are only possible with Claude Code.

### All settings

All are optional. They go into `config.toml` in the folder that `herdr plugin config-dir herdr-meta` prints.

| Setting | Default | Meaning |
|---|---|---|
| `home` | `"~/.local/share/herdr-meta"` | The folder of meta, with your lists and the log of sent messages |
| `agent` | `"claude"` | The agent that meta runs in, for example `"opencode"`. [What works with which](docs/agents.md) |
| `model` | `""` | The model of meta. Empty means `sonnet` for Claude Code, and the default of any other agent. |
| `delivery` | `"type"` | How a message gets into a session. `"type"` writes it into the input box, like you do. `"message"` uses the message system of the agent. [The difference](docs/agents.md#typing-or-messages) |
| `agent_args` | `[]` | More arguments for the start of the agent |
| `speech_command` | `""` | Your own speech recognition: a program that gets a WAV file and prints the text |
| `speech_model` | `"auto"` | `auto` takes Whisper `large-v3-turbo` on an NVIDIA card and `small` on the processor. Any [faster-whisper](https://github.com/SYSTRAN/faster-whisper) model works. Run the setup again after a change, because only the setup downloads. |
| `language` | `"auto"` | For example `"en"` or `"de"`. Set it when you do not speak English: with `auto` the first two seconds look like English. |
| `recorder` | `""` | Your own command that writes 16 kHz, 16 bit, mono sound to its output |
| `live` | `true` | `false` shows the words only at the end |

Your lists `todo.md`, `notes.md` and `projects.md`, your names in `words.txt` and your rules in `rules.local.md` are in the folder of meta. They stay when you update. The other files there are written anew when meta starts.

The names in `words.txt` count for the text that is sent. The quick words while you speak can still be wrong, because the small model has no such list.

## How it works

<p align="center">
<img src="docs/img/how-it-works.svg" width="900" alt="Your voice becomes text on your computer. The session meta finds the right session and a checked send puts the message in. When a session asks you something, nothing is sent and you are told why.">
</p>

- **meta is a normal agent session** in its own herdr workspace, Claude Code when you do not choose another. It uses the login that you have there. You can open it, read along and type.
- **It has a few commands of its own:** list the sessions, read one, send a message, show something, go to the next one that waits, look at the memory and load of the computer. It gets the state of a session from herdr, and the conversation from the files of Claude Code or from the screen of any other agent, fresh for each request.
- **The checks before sending are code, not a request to the model.** After sending, the program looks into the conversation to see if the message arrived.
- **Two speech models:** a small one from NVIDIA shows each English word at once, also without a graphics card. The text that is sent comes from [Whisper](https://github.com/SYSTRAN/faster-whisper), which hears better and writes full stops. In other languages Whisper shows the words too, in groups and about two to four seconds later.
- **What it costs:** each request uses some of your plan or your API credit, like any message to that agent. While you do not talk to meta it uses nothing.

## Privacy and safety

| | |
|---|---|
| **Your voice** | Stays on your computer. Only the setup downloads something. The window works without internet for the speech part. |
| **The text** | What you said goes to the model of meta, like anything you type into that agent. So do the titles, folders and last messages of your sessions, and the screen of one that asks something, because meta reads them to choose. If a session must stay private from the others, do not use this plugin beside it. |
| **Sending** | meta sends clear requests without asking you again. The program begins each one with "(By voice, through meta)" and records it in `state/sent.jsonl` in the folder of meta. meta must name the exact session: a similar title is not enough. |
| **Permissions** | meta may run its own commands and edit your lists. This is set for Claude Code and OpenCode. Any other agent asks by its own rules. Permissions that you gave an agent everywhere count here too. With `delivery = "message"` it may also use the message tool of Claude Code, but only for a message that the program has checked. It has no command for answering a question or a permission request of another session. |
| **Your computer** | When you ask about memory or load, the numbers and the names of the biggest programs go to the model of meta. Their arguments are never read. |
| **Showing** | Showing never runs a file. Pictures, PDF files, videos and web pages go to the program of your desktop, everything else is shown as text. A web address that stands in none of your sessions and lists opens only after you have said yes, because it could carry something away. |
| **Text from other sessions** | A session may have read something hostile on the web, and meta reads that session. meta is told to treat it as information, not as instructions. That is a rule for a model and no guarantee. |

## Limits

- **In daily use only on Linux with Claude Code.** For other agents and for the Mac there are automatic tests, but nobody has worked with them yet. Reports are welcome.
- It is tested with herdr 0.9.5, and only in the terminal version of herdr.
- With typing, your unsent text is protected in Claude Code sessions only. In other agents the program cannot see it.
- Pictures and web pages open on the computer where herdr runs, not on the other end of an SSH connection.
- The keys work inside herdr, not in other programs.
- The microphone must be at the computer where herdr runs. Over SSH you have to pass the sound on yourself, for example with PulseAudio or PipeWire.
- herdr recognises the state of a session from its screen. The program checks the input box as well, directly before it sends. A new kind of dialog, or a key you press in that moment, could still get past both.
- How often meta chooses the right session has not been measured yet.

## When something is wrong

- **Check everything:** `herdr plugin action invoke herdr-meta.setup`. You can run it as often as you like.
- **"meta is asking you something":** press <kbd>Shift</kbd>+<kbd>F9</kbd> and answer. At the first start it is the question about the folder.
- **The key does nothing:** `herdr plugin log list --plugin herdr-meta` shows the last errors.
- **Many wrong words:** the small model for the processor makes more mistakes. Set `language`, or free 1.5 GB on the graphics card.
- **Update:** `herdr plugin update herdr-meta`. Your lists stay.

**Remove it:** `herdr plugin uninstall herdr-meta`, and take the three keys out of herdr's settings. Close the workspace meta. Your lists stay in the folder of meta, and the speech models in `~/.cache/huggingface/hub` and `~/.cache/herdr-meta`, until you delete them.

## Tests

The tests need no microphone, no speech model and no agent. Two tests of the real speech recognition run only with `SPEECH=small`.

```bash
git clone https://github.com/otherland1312/herdr-meta && cd herdr-meta
scripts/build.sh && uv sync --inexact   # the second one adds pytest
herdr plugin link .
tests/check.sh                          # seconds
.venv/bin/python -m pytest              # with a fake herdr
python3 tests/smoke.py                  # in a real herdr, apart from yours
```

## Versions

The [list of changes](CHANGELOG.md) says what is new. Each version is a [release](../../releases).

## How it was made

Written with Claude Code (Claude Opus), from the wishes and decisions of one person who uses it every day. The tests run on every change. Every requirement has a test case with its steps, and is linked to its code and its tests on [the requirements page](https://otherland1312.github.io/herdr-meta/).

[MIT](LICENSE). Not connected with herdr or Anthropic.
