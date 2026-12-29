# All settings

All are optional. They go into `config.toml` in the folder that `herdr plugin config-dir herdr-meta` prints.

| Setting | Default | Meaning |
|---|---|---|
| `home` | `"~/.local/share/herdr-meta"` | The folder of meta, with your lists and the log of sent messages |
| `agent` | `"claude"` | The agent that meta runs in, for example `"opencode"`. [What works with which](agents.md) |
| `model` | `""` | The model of meta. Empty means `sonnet` for Claude Code, and the default of any other agent. |
| `delivery` | `"type"` | How a message gets into a session. `"type"` writes it into the input box, like you do. `"message"` uses the message system of the agent. [The difference](agents.md#typing-or-messages) |
| `agent_args` | `[]` | More arguments for the start of the agent |
| `speech_command` | `""` | Your own speech recognition: a program that gets a WAV file and prints the text |
| `speech_model` | `"auto"` | `auto` takes Whisper `large-v3-turbo` on an NVIDIA card and `small` on the processor. Any [faster-whisper](https://github.com/SYSTRAN/faster-whisper) model works. Run the setup again after a change, because only the setup downloads. |
| `language` | `"auto"` | For example `"en"` or `"de"`. Set it when you do not speak English: with `auto` the first two seconds look like English. |
| `recorder` | `""` | Your own command that writes 16 kHz, 16 bit, mono sound to its output |
| `live` | `true` | `false` shows the words only at the end |

Your lists `todo.md`, `notes.md` and `projects.md`, your names in `words.txt` and your rules in `rules.local.md` are in the folder of meta. They stay when you update. The other files there are written anew when meta starts.

The names in `words.txt` count for the text that is sent. The quick words while you speak can still be wrong, because the small model has no such list.

For other agents, speech programs and microphones there is [a guide with examples](agents.md). Back to the [README](../README.md).
