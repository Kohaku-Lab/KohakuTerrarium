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
keyboard it is `Ctrl+Shift+Space`, on a Mac `⌃⇧V` (Control, Shift, V), also pressed or held; `Esc`
throws the recording away. The browser or the system asks once whether KT may use the microphone.

<img class="when-light" src="../pictures/voice-speak-light.webp#gh-light-mode-only" alt="The message box while it records, with the model that listens" width="416">
<img class="when-dark" src="../pictures/voice-speak-dark.webp#gh-dark-mode-only" alt="The message box while it records, with the model that listens" width="416">

The text goes to where the cursor is. **Undo** takes it out again. When nothing came of it, the
line over the box says why and the recording stays for another try, also after a reload of the
page. It is deleted when it has been written down, when you delete it, when you begin a new one in
that conversation, when you log out of your account, or after a week. Until then it lies in
this browser alone. KT itself keeps no recording.

Browsers open the microphone only on `https` or on the computer itself. A phone that opens KT by
an address such as `http://192.168.1.5:8001` needs the [secure address](use-from-outside.md) or the app. Inside VS Code pages get no microphone.

## The model

**In this browser.** If a package offers a [browser recognizer](ui-extensions.md#browser-dictation), open **Settings → Voice → Model for voice input** on the device where you dictate, then select it under **In this browser**. The same picker is available in **Settings → Models** for users who manage the host. It is never selected automatically. The same recognizer handles dictation and voice conversations. Choose a package you trust: it receives the recording, your custom vocabulary and names related to the input box. It may ignore spelling hints.

A voice conversation keeps the route it started with (KT or the chosen browser recognizer), even after a pause or retry. End it and start another to switch routes. To try a different model on a failed recording, end the conversation and use the recording in the message box. This puts text in the box without sending it.

If transcription fails, KT does not automatically send a browser recording to the host. Retry with the original recognizer, or explicitly choose another destination for this recording only. This does not change the model for the next recording.

With a browser recognizer that offers live preview (UI SDK 1.4), ordinary dictation starts it once the recording reaches
0.4 s and shows provisional text above the box as you speak. That preview is temporary: it never goes into the message
box and is never sent by itself. When you stop, the complete final text is inserted at the cursor; recognizers without
live preview transcribe the finished recording then. If live recognition fails while you are still speaking, recording
continues; when you stop, the line over the box says why and the recording is kept for a whole-recording retry. Retries
always transcribe the finished recording rather than streaming it. Voice conversations never use live preview: they
still transcribe in segments and send on a pause.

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

<img class="when-light" src="../pictures/voice-models-light.webp#gh-light-mode-only" alt="The models on this computer, one in use and others with a button to download them" width="520">
<img class="when-dark" src="../pictures/voice-models-dark.webp#gh-dark-mode-only" alt="The models on this computer, one in use and others with a button to download them" width="520">

They run on Windows (x64), macOS and Linux (x64 and ARM). They do not run on Android: a KT that
runs on the phone itself takes a service, and a phone that opens the KT of a computer uses the
model there. `KT_VOICE_BACKEND=cpu` keeps them off the graphics card, should its driver make
trouble.

**A service.** With the key you have there:

| Service | Models |
| --- | --- |
| OpenAI | GPT Transcribe |
| Mistral | Voxtral Mini Transcribe 3, Voxtral Small Transcribe 3 |
| OpenRouter | GPT Transcribe, Whisper large v3 turbo, Voxtral Mini Transcribe 3.1 |
| Groq | Whisper large v3 turbo, Whisper large v3 |

For Groq, which has a free tier, paste a key in the same place. Another provider, or a server of your own
that answers at `/audio/transcriptions`, takes its model under **Add another model**.

An unpaid account at Groq has 100 recordings a day for each model and 10 a minute (December 2026):
plenty for the microphone button, little for long talks. When the minute is used up, KT waits and goes on by
itself. When the day is, the line over the box says in how many minutes you can speak again, and
keeps the recording.

With [accounts](authentication.md) on, everybody uses the model the administrator chose, and only the
administrator downloads one. The words of each account are its own.

### How exact they are

Thirty sentences about programming, ten each in Chinese with English words, in English and in
German, spoken by computer voices without noise. KT told each model the names, as it always does.

| Model                                                | Right words | Right names and terms | Time for a sentence |
| ---------------------------------------------------- | ----------- | --------------------- | ------------------- |
| Qwen3-ASR 0.6B Taiwan, here, without a graphics card | 94 %        | 66 of 76              | 0.7 s               |
| Whisper large v3 turbo, at Groq                      | 95 %        | 61 of 76              | 0.4 s               |
| Whisper large v3, at Groq                            | 96 %        | 64 of 76              | 0.5 s               |

Without the names it is 54 to 58 of 76. The model on this computer is best in Chinese (97 %) and
weakest in German (89 %). Five minutes in one recording took Groq 2 seconds and this computer
32. Your own voice in a room with noise is harder for all of them.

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

- What you say appears in the message box: while you speak with a model on this computer, sentence
  by sentence with a service. When you pause, it is sent.
- The answer is read aloud while it is written, also what a creature says between its tools.
- Begin to speak, press a key or press **Quiet**, and it is silent. The creature goes on
  working; **Stop** ends its turn, as always. A cough only interrupts it for a moment.
- What you say while a creature waits for an answer is that answer. Permission is never given by
  voice: KT says that it is needed, and you press the button.
- **Pause** closes the microphone. It also closes when you leave KT or when nobody has said a word for
  five minutes. What was not sent by then stays in the message box.

The microphone is open all the time, but only what sounds like speech goes to the model. A
service gets a sentence as one request, because many count requests and take a smallest price for
each. A model on this computer costs nothing.

On loudspeakers a device may not tell your voice from its own. Then **Quiet** or a headset helps.

## Voice messages of chat apps

Your [Gems](gems.md) get what is said in a voice message as text when their model does not hear. The
model for voice input writes it down, with the names it always gets.

## A service of your own

A package can bring services that hear, that read, or both: [Voice
services](custom-modules.md#voice-services).
