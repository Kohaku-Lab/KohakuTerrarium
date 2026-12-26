/** What is read aloud, in which voice, and which language is spoken. */

import { computed, ref } from "vue"

import { useLocaleStore } from "@/platform/i18n/locale"
import {
  getHybridPrefSync,
  onPrefsReplaced,
  readLocalPref,
  setHybridPref,
  writeLocalPref,
} from "@/platform/prefs/uiPrefs"

const READ = "kt.voice.read"
const LANGUAGE = "kt.voice.language"
// The voices of one device are not those of another.
const VOICE = "kt.voice.voice"
const RATE = "kt.voice.rate"

export const READS = ["never", "spoken", "always"]
export const RATES = [0.8, 1, 1.2, 1.5, 1.8]

const read = () => {
  const kept = getHybridPrefSync(READ, "spoken")
  return READS.includes(kept) ? kept : "spoken"
}
const reads = ref(read())
const language = ref(getHybridPrefSync(LANGUAGE, "") || "")
const voice = ref(readLocalPref(VOICE) || "")
const rate = ref(Number(readLocalPref(RATE)) || 1)
onPrefsReplaced(() => {
  reads.value = read()
  language.value = getHybridPrefSync(LANGUAGE, "") || ""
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
    writeLocalPref(VOICE, value || null)
  },
})

export const readingRate = computed({
  get: () => rate.value,
  set(value) {
    rate.value = value
    writeLocalPref(RATE, value === 1 ? null : value)
  },
})
