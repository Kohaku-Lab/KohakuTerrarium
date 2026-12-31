/**
 * Browser-side voice recognizers contributed by packages.
 *
 * A ``voice-recognizer`` contribution is one model offered in voice settings,
 * selected by its ``ext:<package>/<id>`` key. The package entry binds its
 * functions with ``kt.registerVoiceRecognizer(id, recognize, { live })``:
 * ``recognize`` takes ``{ samples, language, words, signal }`` (16 kHz mono Int16
 * samples) and resolves to text; optional ``live`` takes
 * ``{ audio, language, words, signal, preview }`` (an async iterable of Int16
 * chunks) and resolves to the final text. Entries exist only while their
 * package is usable and loaded.
 */

import {
  contributionKey,
  extState,
  findPackage,
  parseContributionKey,
  runtime,
} from "@/ext/kinds/state"

export const VOICE_RECOGNIZER_KIND = "voice-recognizer"

/** Loaded recognizers by selector (``ext:<package>/<id>``). */
const voiceRecognizers = new Map()

// A failed entry load can be retried; manifest errors remain unavailable.
const USABLE_STATUS = ["idle", "loading", "loaded", "error"]

function packageUsable(record) {
  return (
    Boolean(record) &&
    record.enabled !== false &&
    !record.error &&
    (!record.status || USABLE_STATUS.includes(record.status))
  )
}

function abortReason(signal) {
  return signal?.reason || new Error("voice recognizer was unloaded")
}

/** Call the recognizer with ``request``; unloading or cancelling rejects a pending call. */
function boundRecognizer(engine, life) {
  return async (request = {}) => {
    const stop = new AbortController()
    const links = []
    for (const signal of [life, request.signal]) {
      if (!signal) continue
      if (signal.aborted) {
        stop.abort(signal.reason)
        break
      }
      const forward = () => stop.abort(signal.reason)
      signal.addEventListener("abort", forward, { once: true })
      links.push(() => signal.removeEventListener("abort", forward))
    }
    let refuse = null
    const stopped = new Promise((_, reject) => {
      refuse = () => reject(abortReason(stop.signal))
      stop.signal.addEventListener("abort", refuse, { once: true })
    })
    try {
      if (stop.signal.aborted) throw abortReason(stop.signal)
      const input = { ...request, signal: stop.signal }
      const preview = input.preview
      if (typeof preview === "function") {
        input.preview = (text) => {
          if (!life?.aborted) preview(text)
        }
      }
      return await Promise.race([engine(input), stopped])
    } finally {
      stop.signal.removeEventListener("abort", refuse)
      for (const unlink of links) unlink()
    }
  }
}

/** Register the loaded functions of a recognizer; the first registration wins. */
export function registerVoiceRecognizer({ key, engine, signal, live }) {
  if (voiceRecognizers.has(key)) {
    console.warn(`[ui-extensions] voice recognizer ${key} is already registered; ignoring`)
    return false
  }
  const bound = boundRecognizer(engine, signal)
  if (typeof live === "function") bound.live = boundRecognizer(live, signal)
  voiceRecognizers.set(key, bound)
  return true
}

/** Drop every loaded recognizer. */
export function clearVoiceRecognizers() {
  voiceRecognizers.clear()
}

/** Drop the recognizers a package registered, as when its entry fails or is disposed. */
export function removeVoiceRecognizersByPackage(pkg) {
  for (const key of [...voiceRecognizers.keys()]) {
    if (parseContributionKey(key)?.pkg === pkg) voiceRecognizers.delete(key)
  }
}

/** Declared recognizers of usable packages, in display order. */
export function listVoiceRecognizers() {
  const out = []
  for (const record of extState.packages) {
    if (!packageUsable(record)) continue
    for (const contribution of record.contributes || []) {
      if (contribution.kind !== VOICE_RECOGNIZER_KIND) continue
      out.push({
        selector: contributionKey(record.package, contribution.id),
        label: contribution.label || contribution.id,
        description: contribution.description || "",
        order: Number.isFinite(contribution.order) ? contribution.order : 100,
      })
    }
  }
  return out
    .sort((a, b) => a.order - b.order || a.label.localeCompare(b.label))
    .map(({ selector, label, description }) => ({ selector, label, description }))
}

function findVoiceRecognizer(selector) {
  return listVoiceRecognizers().find((one) => one.selector === selector) || null
}

function recognizerFor(selector) {
  const engine = voiceRecognizers.get(String(selector || ""))
  if (!engine) return null
  const pkg = parseContributionKey(selector)?.pkg
  return packageUsable(findPackage(pkg)) ? engine : null
}

/** Load the entry of ``selector``'s package when needed, then return its recognizer or ``null``. */
export async function loadVoiceRecognizer(selector) {
  const key = String(selector || "")
  if (!findVoiceRecognizer(key)) return null
  const pkg = parseContributionKey(key)?.pkg
  if (!pkg) return null
  try {
    await runtime.ensureLoaded(pkg)
  } catch {
    return null
  }
  return recognizerFor(key)
}
