/** What is read aloud, in which voice, and which language is spoken. */

import { computed, ref } from "vue"

import { inPhoneApp } from "@/platform/device/phoneApp"
import { useLocaleStore } from "@/platform/i18n/locale"
import { getHybridPrefSync, onPrefsReplaced, setHybridPref } from "@/platform/prefs/uiPrefs"

const READ = "kt.voice.read"
const LANGUAGE = "kt.voice.language"
// The voices of one device are not those of another.
const VOICE = "kt.voice.voice"
const RATE = "kt.voice.rate"
const PAUSE = "kt.voice.pause"
const TALK = "kt.voice.talk"

export const READS = ["never", "spoken", "always"]
/** After how many seconds of silence what was said in a conversation is sent. */
export const PAUSES = [0.8, 1.3, 2.5]
const USUAL_PAUSE = 1.3
export const RATES = [0.8, 1, 1.2, 1.5, 1.8]

const read = () => {
  const kept = getHybridPrefSync(READ, "spoken")
  return READS.includes(kept) ? kept : "spoken"
}
const pauseKept = () => Number(getHybridPrefSync(PAUSE, USUAL_PAUSE)) || USUAL_PAUSE
const reads = ref(read())
const pause = ref(pauseKept())
const talk = ref(getHybridPrefSync(TALK))
const language = ref(getHybridPrefSync(LANGUAGE, "") || "")
const voice = ref(getHybridPrefSync(VOICE) || "")
const rate = ref(Number(getHybridPrefSync(RATE)) || 1)
onPrefsReplaced(() => {
  reads.value = read()
  pause.value = pauseKept()
  language.value = getHybridPrefSync(LANGUAGE, "") || ""
  talk.value = getHybridPrefSync(TALK)
  voice.value = getHybridPrefSync(VOICE) || ""
  rate.value = Number(getHybridPrefSync(RATE)) || 1
})

/** Which answers are read aloud: none, those to a spoken message, or all. */
export const whatIsRead = computed({
  get: () => reads.value,
  set(value) {
    reads.value = value
    setHybridPref(READ, value === "spoken" ? null : value)
  },
})

/** The language the user speaks as they chose it: its tag, `any` to find it out, "" for the usual. */
export const spokenLanguage = computed({
  get: () => language.value,
  set(value) {
    language.value = value
    setHybridPref(LANGUAGE, value || null)
  },
})

/** What the model is told of the language: that of the page, which for an English page is left open. */
export function languageSaid() {
  if (language.value) return language.value === "any" ? "" : language.value
  const { locale } = useLocaleStore()
  return locale === "en" ? "" : locale
}

/** The voice that reads on this device, "" for the best one for the language of a text. */
export const readingVoice = computed({
  get: () => voice.value,
  set(value) {
    voice.value = value
    setHybridPref(VOICE, value || null)
  },
})

export const readingRate = computed({
  get: () => rate.value,
  set(value) {
    rate.value = value
    setHybridPref(RATE, value === 1 ? null : value)
  },
})

export const pauseThatEnds = computed({
  get: () => pause.value,
  set(value) {
    pause.value = value
    setHybridPref(PAUSE, value === USUAL_PAUSE ? null : value)
  },
})

/** Whether a message box offers to talk; the app of a phone does unless it is switched off. */
export const talkOffered = computed({
  get: () => (talk.value ? talk.value === "on" : inPhoneApp()),
  set(value) {
    talk.value = value ? "on" : "off"
    setHybridPref(TALK, talk.value)
  },
})
