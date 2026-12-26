/**
 * Reads texts aloud, one after the other, on this page: `reading` is what is read now.
 * A key, a press on Stop and speaking oneself end all of it.
 */

import { computed, ref, shallowRef } from "vue"

import { useLocaleStore } from "@/platform/i18n/locale"
import { translate } from "@/platform/i18n/i18n"
import { readingRate, readingVoice } from "@/features/voice/prefs"
import { languageOf, speakable } from "@/features/voice/reading/speakable"
import { findVoices, sayOne, speaks } from "@/features/voice/reading/voices"

const queue = shallowRef([])

/** Why the last text was not read, "" when it was: the word a browser has for it. */
export const readingProblem = ref("")
let voice = null
let lastWho = ""
let round = 0

/** `{ key, who, waits }` of what is read now, or null; `waits` counts those that follow. */
export const reading = computed(() => {
  const now = queue.value[0]
  return now ? { key: now.key, who: now.who, waits: queue.value.length - 1 } : null
})
export const canRead = speaks

const SILENT_KEYS =
  /^(Shift|Control|Alt|Meta|AltGraph|CapsLock|Fn|NumLock|Audio.*|Media.*|Launch.*)$/

function onKey(event) {
  if (SILENT_KEYS.test(event.key) || event.ctrlKey || event.metaKey) return
  // Esc ends one thing at a time: the turn that runs goes on.
  if (event.key === "Escape") {
    event.preventDefault()
    event.stopPropagation()
  }
  stopReading()
}

function listen(on) {
  const change = on ? "addEventListener" : "removeEventListener"
  window[change]("keydown", onKey, true)
  window[change]("pagehide", stopReading)
}

/**
 * Read `text`, Markdown of `who`, after what is being read. `key` names it; what is there
 * under that name is not read twice. `atOnce` ends what goes on first.
 */
export function readAloud({ key, who = "", text, atOnce = false }) {
  if (!canRead()) return
  if (atOnce) stopReading()
  if (queue.value.some((one) => one.key === key)) return
  const { locale } = useLocaleStore()
  const pieces = speakable(text, (name, values) => translate(locale, name, values))
  if (!pieces.length) return
  findVoices()
  const language = languageOf(pieces.join(" "), locale)
  queue.value = [...queue.value, { key, who, pieces, language }]
  if (queue.value.length === 1) void run()
}

async function run() {
  const mine = ++round
  readingProblem.value = ""
  listen(true)
  while (mine === round && queue.value.length) {
    const { who, pieces, language } = queue.value[0]
    const { locale } = useLocaleStore()
    const named = who && lastWho && who !== lastWho
    lastWho = who || lastWho
    const all = named ? [translate(locale, "voice.say.who", { name: who }), ...pieces] : pieces
    for (const piece of all) {
      if (mine !== round) return
      voice = sayOne(piece, { language, voice: readingVoice.value, rate: readingRate.value })
      try {
        await voice.ended
      } catch (error) {
        if (mine !== round) return
        readingProblem.value = error.message || "failed"
        return stopReading()
      }
    }
    if (mine === round) queue.value = queue.value.slice(1)
  }
  if (mine === round) listen(false)
}

/** Read nothing more, neither this nor what waits. */
export function stopReading() {
  if (!queue.value.length) return
  round++
  queue.value = []
  listen(false)
  voice?.stop()
  voice = null
}
