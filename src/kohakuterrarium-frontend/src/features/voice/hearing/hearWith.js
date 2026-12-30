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

async function inBrowser(source, samples, said, signal, own) {
  const [engine, words] = await Promise.all([
    browserRecognizers.load(source.selector),
    own ?? vocabulary(signal),
  ])
  signal.throwIfAborted()
  if (!engine) throw failure("client_missing", source.label)
  try {
    const text = await engine({
      samples: samples.slice(),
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

export async function hearWith(source, samples, said, signal, own) {
  signal.throwIfAborted()
  const result =
    source.kind === "client"
      ? await inBrowser(source, samples, said, signal, own)
      : await voiceAPI.hear(toWav(samples), said, signal)
  signal.throwIfAborted()
  if (typeof result?.text !== "string") throw failure("failed")
  if (!result.text.trim()) throw failure("silent")
  return result
}
