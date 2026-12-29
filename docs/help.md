# Help

## When something is wrong

- **Check everything:** `herdr plugin action invoke herdr-meta.setup`. You can run it as often as you like.
- **"meta is asking you something":** press <kbd>Shift</kbd>+<kbd>F9</kbd> and answer. At the first start it is the question about the folder.
- **The key does nothing:** `herdr plugin log list --plugin herdr-meta` shows the last errors.
- **<kbd>F9</kbd> asks if you want the voice:** the speech recognition is not installed yet. Say yes, or use only <kbd>F10</kbd>.
- **Many wrong words:** the small model for the processor makes more mistakes. Set [`language`](settings.md), or free 1.5 GB on the graphics card.
- **Update:** `herdr plugin update herdr-meta`. Your lists stay.

## Remove it

`herdr plugin uninstall herdr-meta`, and take the three keys out of herdr's settings. Close the workspace meta. Your lists stay in the folder of meta, and the speech models in `~/.cache/huggingface/hub` and `~/.cache/herdr-meta`, until you delete them.

## Run the tests

The tests need no microphone, no speech model and no agent. Two tests of the real speech recognition run only with `SPEECH=small`.

```bash
git clone https://github.com/otherland1312/herdr-meta && cd herdr-meta
scripts/build.sh speech && uv sync --inexact   # the second one adds pytest
herdr plugin link .
tests/check.sh                          # seconds
.venv/bin/python -m pytest              # with a fake herdr
python3 tests/smoke.py                  # in a real herdr, apart from yours
```

Back to the [README](../README.md).
