/** The recognition step shared by dictation and talking. The caller owns the recording. */
import { toWav } from "@/features/voice/microphone/sound"
import { browserRecognizers } from "@/features/voice/recognizers"
import { voiceAPI } from "@/platform/api/voice"

export function sourceAt(client) {
  return client
    ? { kind: "client", selector: client.selector, label: client.label }
    : { kind: "server" }
}

function failure(voiceCode, message = "") {
  return Object.assign(new Error(message), { voiceCode })
}

export async function vocabulary(signal) {
  try {
    const settings = await voiceAPI.settings({ signal, timeout: 1000 })
    return Array.isArray(settings.words) ? settings.words : []
  } catch {
    return []
  }
}

/** User vocabulary first, then the names at the microphone, bounded as in llm/voice/words.py. */
function hints(own, names) {
  const words = new Map()
  for (const item of [...own, ...(names || [])]) {
    if (typeof item !== "string") continue
    const word = item.replace(/[<>\s]+/g, " ").replace(/^[ ,、]+|[ ,、]+$/g, "")
    const key = word.toLowerCase()
    if (word.length > 1 && word.length <= 60 && !words.has(key)) words.set(key, word)
    if (words.size === 200) break
  }
  return [...words.values()]
}

async function inBrowser(source, said, signal, own, engineOrLoad, input) {
  const [engine, words] = await Promise.all([engineOrLoad, own ?? vocabulary(signal)])
  signal.throwIfAborted()
  if (!engine) throw failure("client_missing", source.label)
  try {
    const text = await engine({
      ...input,
      language: said.language || "",
      words: hints(words, said.names),
      signal,
    })
    if (typeof text !== "string") throw new TypeError("Voice recognizer must return text")
    return { text, name: source.label }
  } catch (error) {
    signal.throwIfAborted()
    throw failure("client_failed", String(error?.message || error || ""))
  }
}

function checked(result, signal) {
  signal.throwIfAborted()
  if (typeof result?.text !== "string") throw failure("failed")
  if (!result.text.trim()) throw failure("silent")
  return result
}

export async function hearWith(source, samples, said, signal, own) {
  signal.throwIfAborted()
  const result =
    source.kind === "client"
      ? await inBrowser(source, said, signal, own, browserRecognizers.load(source.selector), {
          samples: samples.slice(),
        })
      : await voiceAPI.hear(toWav(samples), said, signal)
  return checked(result, signal)
}

/** One reader over this recording's blocks, including those delivered while closing the mic. */
export function startDictation(live, source, said, pieces, signal, preview) {
  let closed = false
  let wake = null
  let active = true
  let drained = false
  function notify() {
    wake?.()
    wake = null
  }
  function wait() {
    return new Promise((resolve) => {
      wake = resolve
    })
  }
  async function* read() {
    let index = 0
    while (active) {
      signal.throwIfAborted()
      if (index < pieces.length) yield pieces[index++].slice()
      else if (closed) {
        drained = true
        return
      } else await wait()
    }
    signal.throwIfAborted()
  }
  signal.addEventListener("abort", notify, { once: true })
  // An early failure must not stop recording. Report it when the user finishes.
  const result = inBrowser(source, said, signal, undefined, live, {
    audio: read(),
    preview(text) {
      if (active && !signal.aborted && typeof text === "string") preview(text)
    },
  })
    .catch((error) => ({ error }))
    .finally(() => {
      active = false
      signal.removeEventListener("abort", notify)
      notify()
    })
  return {
    notify,
    async finish() {
      closed = true
      notify()
      const answer = await result
      if ("error" in answer) throw answer.error
      if (!drained)
        throw failure("client_failed", "Recognition ended before the recording was read")
      return checked(answer, signal)
    },
  }
}
