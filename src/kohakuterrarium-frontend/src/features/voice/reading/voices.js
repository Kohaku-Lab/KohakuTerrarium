/**
 * The voices of this device and how they say one sentence: those of the KT app on a phone,
 * of the browser, and of packages, whose names begin with `pkg:`.
 */

import { shallowRef } from "vue"

import { voiceAPI } from "@/platform/api/voice"
import { appCan } from "@/features/voice/microphone/appMicrophone"
import { hand, onHand } from "@/platform/device/phoneHands"

export const OF_PACKAGE = "pkg:"
const synth = () => (typeof window === "undefined" ? null : window.speechSynthesis)
const byApp = () => appCan("voice")

/** The voices of this device: `[{ id, name, language, away }]`; `away` ones are read by a service of the browser's maker. */
export const deviceVoices = shallowRef([])
/** Those of packages, once `loadPackageVoices` was asked. */
export const packageVoices = shallowRef([])

function look() {
  deviceVoices.value = byApp()
    ? hand("voices").voices || []
    : (synth()?.getVoices() || []).map((one) => ({
        id: one.voiceURI,
        name: one.name,
        language: one.lang.replace("_", "-"),
        away: !one.localService,
      }))
}

let looking = false
/** Find the voices of this device; some browsers tell them only later. */
export function findVoices() {
  look()
  if (looking) return
  looking = true
  synth()?.addEventListener?.("voiceschanged", look)
  onHand("voices", look)
}

/** Ask for the voices of packages; without an answer those before stay. */
export async function loadPackageVoices() {
  try {
    packageVoices.value = (await voiceAPI.voices()).filter((one) => one.available)
  } catch {
    // A server that is away or older says nothing of them.
  }
}

/** Whether anything can be read on this device. */
export const speaks = () => byApp() || !!synth()

const near = (a, b) => a.toLowerCase().split("-")[0] === b.toLowerCase().split("-")[0]

/** The voice for `language`: the chosen one where it speaks it, else the nearest, those of this device first. */
export function voiceFor(language, chosen) {
  const all = deviceVoices.value
  const own = all.find((one) => one.id === chosen)
  if (own && near(own.language, language)) return own
  const fit = all.filter((one) => near(one.language, language))
  const exact = fit.filter((one) => one.language.toLowerCase() === language.toLowerCase())
  const pool = exact.length ? exact : fit
  return (
    pool.find((one) => /natural|neural|premium|enhanced/i.test(one.name)) ||
    pool.find((one) => !one.away) ||
    pool[0] ||
    null
  )
}

function sayInBrowser(text, { language, voice, rate }) {
  const said = new SpeechSynthesisUtterance(text)
  const found = voiceFor(language, voice)
  said.voice =
    synth()
      .getVoices()
      .find((one) => one.voiceURI === found?.id) || null
  said.lang = found?.language || language
  said.rate = rate
  const ended = new Promise((resolve, reject) => {
    said.onend = resolve
    said.onerror = ({ error }) =>
      ["canceled", "interrupted"].includes(error) ? resolve() : reject(new Error(error))
  })
  synth().speak(said)
  // Kept with the promise: a browser may drop the events of one nobody holds.
  return { ended: ended.then(() => said && undefined), stop: () => synth().cancel() }
}

let count = 0
function sayInApp(text, { language, voice, rate }) {
  const id = `s${++count}`
  const ended = new Promise((resolve, reject) => {
    const forget = onHand("said", (told) => {
      if (told.id !== id || told.state === "begun") return
      forget()
      if (told.state === "failed") reject(new Error("failed"))
      else resolve()
    })
  })
  hand("say", { id, text, language, voice: voiceFor(language, voice)?.id || "", rate })
  return { ended, stop: () => hand("say-stop") }
}

function sayByPackage(text, { language, voice, rate }) {
  const asked = new AbortController()
  const audio = new Audio()
  let url = ""
  let release = () => {}
  const ended = (async () => {
    try {
      const sound = await voiceAPI.say(
        text,
        { voice: voice.slice(OF_PACKAGE.length), language },
        asked.signal,
      )
      url = URL.createObjectURL(sound)
      audio.src = url
      audio.playbackRate = rate
      await new Promise((resolve, reject) => {
        release = resolve
        audio.onended = resolve
        audio.onerror = () => reject(new Error("failed"))
        audio.play().catch(reject)
      })
    } catch (error) {
      if (!asked.signal.aborted) throw error
    } finally {
      URL.revokeObjectURL(url)
    }
  })()
  const stop = () => {
    asked.abort()
    audio.pause()
    release()
  }
  return { ended, stop }
}

/** Say one sentence: `{ ended, stop }`; `ended` rejects when it could not be said. */
export function sayOne(text, how) {
  if (how.voice.startsWith(OF_PACKAGE)) return sayByPackage(text, how)
  return byApp() ? sayInApp(text, how) : sayInBrowser(text, how)
}
