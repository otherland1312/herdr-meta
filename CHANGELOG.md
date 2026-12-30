# Changes

## 0.6.0, not released yet

- New: a finished session stays among those that wait when its last words are a question. Before, it was gone after one look.
- New: F7 keeps the session in front of you for later, or takes it out. Run the setup once to add the key.
- New: type in the F9 window instead of speaking. This works without the voice too, so you can try everything with about 1 MB.
- New: answer back. After an answer you can type at once or press F9 to speak, and the answer stays in view. Before, every letter closed the window.
- New: meta can start a new session, in a space and a folder that you name, with a first message.
- New: F9 works where you type to meta itself. The words go into the field, and you send them.
- Better: the view of meta itself has a line that says how to close it. It is Shift+F9.
- Better: F10 shows the last words of the session in the notification.
- Better: the setup adds the keys before it asks about the voice.

## 0.5.0, 29 December 2026

- New: the F9 window shows who waits for you, each with its last question or sentence. Press its number to go there. This works without the voice too.
- New: F8 and a name go to that session, tab or workspace, usually as soon as you have said it. A part of the name is enough, such as "punk" for "Vegapunk". You can also type it. Run the setup once to add the key.
- Better: the speech recognition gets the names of your tabs and workspaces too, so it writes unusual names correctly more often.
- Better: the setup shows that it is still loading, and one key answers its questions. Before, a key that was pressed too early spoiled the answer.
- Better: a message goes to no session when its name is the title of one session and the tab of another.
- Better: long answers keep the line with the keys, and names with umlauts or in Chinese, Japanese and Korean letters fit into the windows.

## 0.4.0, 29 December 2026

- New: the installation is small. F10, the key to the next session that waits, works at once with about 1 MB. The setup asks if you want the voice too, and says how much it downloads.
- When you already use the voice, the update keeps it.

## 0.3.0, 29 December 2026

- New: ask for the memory, the processor, the disks or the graphics card, and the answer with the biggest programs appears in the window.
- New: `delivery = "message"` sends with the message system of Claude Code and OpenCode instead of typing. Text that you have not sent stays in its place. Typing is still the default.

## 0.2.0, 28 December 2026

- New: F10 goes through the sessions that wait for you, one after another. You can also say it. Run the setup once to add the key.
- New: "show me ..." puts a session, a tab, a file, a picture, a web page or a longer text on the screen.
- New: each requirement has a test case with its steps and the expected result.
- Better: meta itself no longer counts as one of your sessions while it starts.

## 0.1.0, 28 December 2026

- New: press a key and speak. The words appear one by one while you talk, and the session meta puts them into the right session.
- New: ask "where am I needed?" and get the sessions that wait for you, with what they need.
- New: meta keeps to-dos, notes and projects in plain Markdown files.
- New: speech becomes text on your own computer, on an NVIDIA graphics card or on the processor.
- New: a list of names that the speech recognition should know.
- New: every part can be changed: the agent, the speech recognition and the recorder.
- New: a setup that checks everything, downloads the speech model and adds the keys when you agree.
- New: meta does not write into a session that asks you something. In Claude Code it also leaves alone a session with text you have not sent.
