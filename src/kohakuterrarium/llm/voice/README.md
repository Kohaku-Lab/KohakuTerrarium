# llm/voice

A recording becomes text, by a model of a service, of a package or of this computer. Who speaks,
and which names they may say, is known one layer up (`studio/voice/`).

| Module | What it holds |
|--------|---------------|
| `service.py` | what a package fills: `VoiceService`, with `Heard`, `VoiceModel`, `VoiceError` |
| `packages.py` | the services that packages bring under `voice_services:` |
| `models.py` | the models of providers, prices, services that are offered though KT has no chat models of them |
| `transcriptions.py` | the endpoint `audio/transcriptions`, and how each service takes names and languages |
| `choice.py` | every model there is, the chosen one, and the usual one while none is chosen |
| `hear.py` | one recording from its samples to the text: cut, heard, joined, written |
| `sound.py` | a WAV file: its samples, whether it is silent, where to cut it |
| `words.py` | the names, tidied, as a prompt, and whether a model only repeated them |
| `written/` | Chinese in the characters of the page; `characters.txt` is made by `scripts/chinese_characters.py` |
| `local/` | the models of this computer |

## The models of this computer

`catalog.py` lists them with size, licence and hash, `wheels.py` the engine (transcribe.cpp, made
by `scripts/voice_wheels.py`). `place.py` fetches both on a press into `<config>/voice/` and
deletes them. `process.py` starts `ear.py` in a process of its own, which imports nothing of KT:
an engine that crashes takes nothing along, and its memory is given back after five minutes
without a recording. `KT_VOICE_BACKEND` names the backend of the engine, such as `cpu`.
