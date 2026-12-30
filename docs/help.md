# Help

## When something is wrong

- **Check everything:** `herdr plugin action invoke herdr-meta.setup`. You can run it as often as you like.
- **"meta is asking you something":** press <kbd>Tab</kbd> and answer there. <kbd>Shift</kbd>+<kbd>F9</kbd> closes that view. At the first start it is the question about the folder.
- **The key does nothing:** `herdr plugin log list --plugin herdr-meta` shows the last errors. When it shows nothing, the key did not arrive: your computer or your terminal uses it for something else. [Choose another one](../README.md#install).
- **<kbd>F9</kbd> does not listen:** the speech recognition is not installed yet. Press <kbd>Tab</kbd> in the window to add it, or type.
- **Many wrong words:** the small model for the processor makes more mistakes. Set [`language`](settings.md), or free 1.5 GB on the graphics card.
- **Update:** `herdr plugin update herdr-meta`. Your lists stay.

## Remove it

`herdr plugin uninstall herdr-meta`, and take the five keys out of herdr's settings. Close the workspace meta. Your lists stay in the folder of meta, and the speech models in `~/.cache/huggingface/hub` and `~/.cache/herdr-meta`, until you delete them.

## Run the tests

The tests need no microphone, no speech model and no agent. Two tests of the real speech recognition run only with `SPEECH=small`.

```bash
git clone https://github.com/otherland223/herdr-meta && cd herdr-meta
scripts/build.sh speech && uv sync --inexact   # the second one adds pytest
herdr plugin link .
tests/check.sh                          # seconds
.venv/bin/python -m pytest              # with a fake herdr
python3 tests/smoke.py                  # in a real herdr, apart from yours
```

Back to the [README](../README.md).
