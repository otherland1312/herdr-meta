# Use it with other agents, speech programs and microphones

herdr-meta is made of parts that do not know each other. You can change one and leave the rest.

| Part | Built in | How to change it |
|---|---|---|
| The agent that meta runs in | Claude Code, OpenCode, and in a general way every agent that herdr can start | `agent = "codex"` in the settings |
| The sessions that get messages | Every agent that herdr knows | Nothing to do |
| Speech to text | Whisper, on an NVIDIA card or the processor | `speech_command`, any program |
| Words while you speak | A small English model, else Whisper | `live = false` turns it off |
| The microphone | `arecord`, `parecord`, `rec` or `ffmpeg`, whichever is there | `recorder`, any program |
| The keys | F9 and Shift+F9 | herdr's settings |

The settings are explained in the [README](../README.md#settings).

## Meta in another agent

```toml
agent = "opencode"
model = "ollama/qwen3-coder:30b"     # as the agent writes it. Leave it out for its default
agent_args = []                      # more arguments for its start, for example to choose a model
```

Close the workspace meta afterwards. The next press of the key starts the new one.

The names are those of `herdr agent start --help`. For Claude Code and OpenCode the program also writes the permissions, so that meta may use its own commands without asking. **Any other agent will ask you at first.** Allow it the commands that begin with `bin/meta`, and nothing more.

`model` is written into the settings of Claude Code and OpenCode. For other agents use `agent_args`.

## What works with which agent

| | Claude Code | Every other agent |
|---|---|---|
| State: asks, works, finished | yes | yes, from herdr |
| What it said | from its conversation file | from its visible screen |
| Message while it works | yes, it waits in the queue | no, only when it is finished |
| Protects your unsent text | yes | **no, the program cannot see it** |
| Checks that the message arrived | in the conversation file | on the screen |

## Add an agent properly

One file in [`herdr_meta/agents/`](../herdr_meta/agents) with the name that herdr uses. It changes only what is different from [`other.py`](../herdr_meta/agents/other.py). This is a complete one for an agent whose input line begins with `›`:

```python
"""Codex."""
from .other import Other


class Agent(Other):
    takes_when_busy = True

    def draft(self, pane):
        lines = [line for line in self.screen(pane).splitlines() if line.startswith("›")]
        return lines[-1][1:].strip() if lines else None
```

It is an example and was not tried with Codex. [`claude.py`](../herdr_meta/agents/claude.py) shows everything that is possible.

## Your own speech recognition

```toml
speech_command = "my-speech-program --language en"
```

The program gets the path of a WAV file (16 kHz, 16 bit, mono) as its last argument and prints the text. This way you can use whisper.cpp on an AMD card or a Mac, or a service on the internet. With a service your voice leaves your computer.

A program that does not fit gets a small script around it. For whisper.cpp:

```bash
#!/bin/sh
exec whisper-cli -m ~/models/ggml-large-v3-turbo.bin -nt -np -f "$1"
```

It does not get the list in `words.txt`, so give your program its own list if it can use one. The words while you speak still come from the small English model. In other languages the text then appears at the end.

## Your own recorder

```toml
recorder = "ffmpeg -v error -f pulse -i my_microphone -ar 16000 -ac 1 -f s16le -"
```

It writes 16 kHz, 16 bit, mono sound without a header to its output until it is stopped. With `ssh` in front it can also record on another computer.
