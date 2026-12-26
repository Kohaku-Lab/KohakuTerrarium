# studio/voice

What one account says and hears. `llm/voice/` holds the models; here is what only the
management knows: the names a user may say, and which package reads aloud.

| Module | What it holds |
|--------|---------------|
| `heard.py` | a recording to its text: the names that go along, the characters of the page |
| `files.py` | a sound file to its text: a voice message of a chat app, for a model that does not hear |
| `spoken.py` | the voices that packages bring, and a text as sound |

The page records, and reads aloud with the voices of the browser or the phone
(`features/voice/` in the frontend). A recording is only in the memory while the model
hears it.
