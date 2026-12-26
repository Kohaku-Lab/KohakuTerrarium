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

/** `{ key, who, sentences, at }` each: `at` is the sentence that comes. */
const queue = shallowRef([])
const held = ref(false)

/** Why the last text was not read, "" when it was: the word a browser has for it. */
export const readingProblem = ref("")
/** How often reading was ended: what was being written then is not read either. */
export const endings = ref(0)
let voice = null
let lastWho = ""
let round = 0

/** `{ key, who, waits }` of what is read now, or null; `waits` counts those that follow. */
export const reading = computed(() => {
  const now = held.value ? null : queue.value[0]
  return now ? { key: now.key, who: now.who, waits: queue.value.length - 1 } : null
})
export const canRead = speaks

/** What was said in the last moments: `[{ text, at }]`. */
let said = []
const RECENT_MS = 15000
export const justRead = () =>
  said
    .filter((one) => Date.now() - one.at < RECENT_MS)
    .map((one) => one.text)
    .join(" ")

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

function sentencesOf(text) {
  const { locale } = useLocaleStore()
  const pieces = speakable(text, (name, values) => translate(locale, name, values))
  const language = languageOf(pieces.join(" "), locale)
  return pieces.map((piece) => ({ text: piece, language }))
}

function put(one) {
  findVoices()
  queue.value = [...queue.value, { ...one, at: 0 }]
  if (queue.value.length === 1 && !held.value) void run()
}

/**
 * Read `text`, Markdown of `who`, after what is being read. `key` names it; what is there
 * under that name is not read twice. `atOnce` ends what goes on first.
 */
export function readAloud({ key, who = "", text, atOnce = false }) {
  if (!canRead()) return
  if (atOnce) stopReading()
  if (queue.value.some((one) => one.key === key)) return
  const sentences = sentencesOf(text)
  if (sentences.length) put({ key, who, sentences })
}

/** Read `text` too, which follows in what is named `key`. */
export function readOn({ key, who = "", text }) {
  if (!canRead()) return
  const sentences = sentencesOf(text)
  if (!sentences.length) return
  const there = queue.value.find((one) => one.key === key)
  if (there) there.sentences.push(...sentences)
  else put({ key, who, sentences })
}

async function run() {
  const mine = ++round
  readingProblem.value = ""
  listen(true)
  while (mine === round && queue.value.length) {
    const now = queue.value[0]
    if (now.who && lastWho && now.who !== lastWho) {
      const { locale } = useLocaleStore()
      now.sentences.unshift({
        text: translate(locale, "voice.say.who", { name: now.who }),
        language: locale,
      })
    }
    lastWho = now.who || lastWho
    for (; now.at < now.sentences.length; now.at++) {
      const { text, language } = now.sentences[now.at]
      said = [...said.slice(-20), { text, at: Infinity }]
      voice = sayOne(text, { language, voice: readingVoice.value, rate: readingRate.value })
      try {
        await voice.ended
      } catch (error) {
        if (mine !== round) return
        readingProblem.value = error.message || "failed"
        return stopReading()
      } finally {
        said.forEach((one) => (one.at = Math.min(one.at, Date.now())))
      }
      if (mine !== round) return
    }
    queue.value = queue.value.slice(1)
  }
  if (mine === round) listen(false)
}

function hush() {
  round++
  listen(false)
  voice?.stop()
  voice = null
}

/** Read nothing more, neither this nor what waits. */
export function stopReading() {
  endings.value++
  held.value = false
  if (!queue.value.length) return
  queue.value = []
  hush()
}

/** Be silent for now; `goOnReading` begins again with the sentence that was cut off. */
export function holdReading() {
  if (held.value) return
  held.value = true
  if (queue.value.length) hush()
}

export function goOnReading() {
  if (!held.value) return
  held.value = false
  if (queue.value.length) void run()
}
