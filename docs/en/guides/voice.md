---
title: Voice
summary: "Speak into the message box, with a model of a service or one on your own computer, and have answers read aloud."
tags:
  - guides
  - frontend
  - models
---

# Voice

Every message box of the page and of the app has a microphone. What you say is written into the
box; you read it and send it yourself. The answer to a spoken message is read aloud.

## Where to set it

| What                                                            | In the page                                                | In ktui | As a command                                                    |
| --------------------------------------------------------------- | ---------------------------------------------------------- | ------- | --------------------------------------------------------------- |
| Choose the model that writes down what you say, or download one | Settings → **Models** → **Model for voice input** | | `kt config voice set <name>`, `kt config voice download <name>` |
| Names and terms you say often | Settings → **Voice** → **Your own words** | | `kt config voice words <word> …` |
| The language you speak | Settings → **Voice** → **You speak** | | |
| Which answers are read aloud, by which voice | Settings → **Voice** → **Read answers aloud** | | |
| Talk by voice in both directions, and how long a pause sends what you said | Settings → **Voice** → **Talking** | | |

A terminal has no microphone: ktui shows where to find this and no more.

## Speaking

Press the microphone, speak, press it again. Or hold it and let go when you are done. With the
keyboard it is `Ctrl+Shift+Space`, also pressed or held; `Esc` throws the recording away. The
browser or the system asks once whether KT may use the microphone.

The text goes to where the cursor is. **Undo** takes it out again. When nothing came of it, the
line over the box says why and the recording stays for another try, also after a reload of the
page. It is deleted when it has been written down, when you delete it, when you begin a new one in
that conversation, when you log out of your account, or after a week. Until then it lies in
this browser alone. KT itself keeps no recording.

Browsers open the microphone only on `https` or on the computer itself. A phone that opens KT by
an address such as `http://192.168.1.5:8001` needs the [secure address](use-from-outside.md) or the app. Inside VS Code pages get no microphone.

## The model

While you have chosen none, the first of these hears that is there: one on this computer, one
that a package brings, one of a provider you have a key for. Where there is none, the Android
app opens the speech screen of the phone. The line over the box names it while
you speak.

**On this computer.** Settings show the size and the licence, and nothing is downloaded before you
press the button. These models need no graphics card and end by themselves when nobody has spoken
for five minutes. "This computer" is the one KT runs on, also when you speak into your phone.

| Model                  | For                                                              | Download |
| ---------------------- | ---------------------------------------------------------------- | -------- |
| Qwen3-ASR 0.6B Taiwan  | Chinese as it is spoken in Taiwan, with English words in between | 811 MB   |
| Qwen3-ASR 0.6B         | many languages                                                   | 811 MB   |
| Breeze ASR 25          | Chinese of Taiwan with English; slower, needs more memory        | 1.1 GB   |
| Whisper large v3 turbo | many languages; exact and the slowest without a graphics card    | 547 MB   |

They run on Windows (x64), macOS and Linux (x64 and ARM). They do not run on Android: a KT that
runs on the phone itself takes a service, and a phone that opens the KT of a computer uses the
model there. `KT_VOICE_BACKEND=cpu` keeps them off the graphics card, should its driver make
trouble.

**A service.** OpenAI and OpenRouter hear with the key you have there. For Groq, which has a free
tier, paste a key in the same place. Another provider, or a server of your own that answers at
`/audio/transcriptions`, takes its model under **Add another model**.

With [accounts](authentication.md) on, everybody uses the model the administrator chose, and only the
administrator downloads one. The words of each account are its own.

## Names

A model that does not know a name writes something that sounds like it. So KT tells it, with every
recording: your own words, the creatures and channels of the conversation, the project, its
branch, the open file, and your packages. **With a service, these names leave your computer
together with the recording.** With a model on this computer nothing does.

Chinese is written in the characters of the page's language.

## Reading aloud

**When I spoke** is the usual: the answer to a message you spoke is read, others are not. Every
answer also has a button for it. Of a turn the last text is read, not what the creature did on
the way. When several creatures answer, they wait for each other, and KT says who it is.

- Code, tables and formulas are only named: "3 lines of Python, on the screen".
- Of a path only the file is read, of a link only its text.
- A question is read with its choices. When a creature waits for your permission, KT says that it
  does; you give it by pressing the button, never by speaking.

It ends when you press a key or **Stop reading**, or begin to speak. Reading costs no tokens. The
creature is told that you listen, beside the spoken message, so that it begins with the answer.

The voices are those of your browser or phone; some of them are read by a service of the
browser's maker, which the list says. Packages can bring more.

## Talking (experimental)

The headset beside the microphone begins a conversation by voice. The app on a phone shows it;
elsewhere **Settings → Voice → Button for talking** does. It is the ordinary conversation, with
all of its text on the screen:

- What you say appears in the message box while you speak. When you pause, it is sent.
- The answer is read aloud while it is written, also what a creature says between its tools.
- Begin to speak, press a key or press **Quiet**, and it is silent. The creature goes on
  working; **Stop** ends its turn, as always. A cough only interrupts it for a moment.
- What you say while a creature waits for an answer is that answer. Permission is never given by
  voice: KT says that it is needed, and you press the button.
- **Pause** closes the microphone. It also closes when you leave KT or when nobody has said a word for
  five minutes. What was not sent by then stays in the message box.

The microphone is open all the time, but only what sounds like speech goes to the model. With a
service that is more than with the microphone button: a long sentence is sent several times, so that you see it
while you speak. A model on this computer costs nothing.

On loudspeakers a device may not tell your voice from its own. Then **Quiet** or a headset helps.

## Voice messages of chat apps

Your [Gems](gems.md) get what is said in a voice message as text when their model does not hear. The
model for voice input writes it down, with the names it always gets.

## A service of your own

A package can bring services that hear, that read, or both: [Voice
services](custom-modules.md#voice-services).
