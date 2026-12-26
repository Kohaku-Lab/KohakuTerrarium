import { computed, onBeforeUnmount, onDeactivated, ref, shallowRef, watch } from "vue"

import { apiErrorDetail } from "@/platform/api/apiErrors"
import { voiceAPI } from "@/platform/api/voice"
import { dropRecording, keepRecording, keptRecording } from "@/platform/prefs/keptRecordings"
import { failureOf } from "@/features/voice/hearing/failure"
import { hearingModel, lookForModel } from "@/features/voice/hearing/model"
import { leaveMicrophone, takeMicrophone } from "@/features/voice/microphone/holder"
import { microphoneProblem, openMicrophone, reasonOf } from "@/features/voice/microphone/microphone"
import { joined, secondsOf, toWav } from "@/features/voice/microphone/sound"
import { languageSaid } from "@/features/voice/prefs"
import { stopReading } from "@/features/voice/reading/reader"
import { handAndHear, phoneListens } from "@/platform/device/phoneHands"

/** Shorter than this it was a slip of the finger. */
const SHORTEST_S = 0.4
/** How many levels the line over the box draws. */
const LEVELS = 28

/**
 * Speaking into one message box. `place()` names the conversation the recording belongs to, ""
 * for none; `names()` is what the user may say there, `{ names, folder }`; `write(place, text)` puts the text into
 * the box and gives `{ undo, stands }`.
 *
 * `state` is `idle`, `opening`, `recording`, `writing`, `failed`, `dropped` or `written`; `problem`
 * says why nothing was heard: `{ code, detail }`. A recording stays until it is written down or
 * thrown away.
 */
export function useVoiceInput({ place, names, write }) {
  const state = ref("idle")
  const problem = shallowRef(null)
  const seconds = ref(0)
  const levels = ref([])
  /** What is or was recorded: `{ place, samples, names, language, at }`. */
  let kept = null
  let microphone = null
  let pieces = []
  let attempt = 0
  let asked = null
  const done = shallowRef(null)

  const hasRecording = computed(() => state.value === "failed" && problem.value?.kept === true)

  function fail(code, { detail = "", kept = false } = {}) {
    problem.value = { code, detail, kept }
    state.value = "failed"
  }

  function begin(at) {
    pieces = []
    seconds.value = 0
    levels.value = []
    kept = { place: at, ...names(), language: languageSaid(), at: Date.now() }
  }

  async function start() {
    if (["opening", "recording", "writing"].includes(state.value)) return
    const at = place()
    if (!at) return
    takeMicrophone(stop)
    stopReading()
    if (phoneListens() && !hearingModel.value) {
      const looked = ++attempt
      state.value = "opening"
      if (!(await lookForModel()) && looked === attempt) return hearByPhone(at)
      if (looked !== attempt) return
    }
    const here = microphoneProblem()
    if (here) return fail(here)
    const mine = ++attempt
    state.value = "opening"
    void lookForModel()
    problem.value = null
    done.value = null
    try {
      const opened = await openMicrophone({
        heard: (samples, level) => mine === attempt && take(samples, level),
        lost: () => mine === attempt && stop(),
      })
      if (mine !== attempt) return void opened.close()
      microphone = opened
      begin(at)
      state.value = "recording"
    } catch (error) {
      if (mine !== attempt) return
      const why = reasonOf(error)
      // KT was left before anything was heard.
      if (why === "off") void rest()
      else fail(why)
    }
  }

  /** Where KT has no model that hears, a screen of the phone listens and writes. */
  async function hearByPhone(at) {
    const mine = ++attempt
    problem.value = null
    done.value = null
    state.value = "writing"
    const { text } = await handAndHear("speak", { language: languageSaid() || "" }, "spoken")
    if (mine !== attempt) return
    if (!text || place() !== at) return rest()
    done.value = { ...write(at, text), byPhone: true }
    state.value = "written"
  }

  function take(samples, level) {
    if (state.value !== "recording") return
    pieces.push(samples)
    seconds.value += secondsOf(samples)
    levels.value = [...levels.value, level].slice(-LEVELS)
  }

  /** Close the microphone; the recording is in `kept` then. */
  async function close() {
    const open = microphone
    microphone = null
    leaveMicrophone(stop)
    await open?.close()
    kept.samples = joined(pieces)
    pieces = []
  }

  /** End the recording and have it written down. */
  async function stop() {
    if (state.value === "opening") return cancel()
    if (state.value !== "recording" || !microphone) return
    await close()
    if (secondsOf(kept.samples) < SHORTEST_S) return rest()
    void keepRecording(kept.place, { ...kept })
    await writeDown()
  }

  /** End what goes on: an open recording can still be got back with `retry`. */
  async function cancel() {
    asked?.abort()
    if (state.value === "recording" && microphone) {
      await close()
      if (secondsOf(kept.samples) < SHORTEST_S) return rest()
      state.value = "dropped"
      return
    }
    attempt++
    state.value = state.value === "writing" && kept ? "dropped" : "idle"
  }

  async function writeDown() {
    const mine = ++attempt
    const recording = kept
    state.value = "writing"
    problem.value = null
    asked = new AbortController()
    try {
      const { samples, ...said } = recording
      const { text, name } = await voiceAPI.hear(toWav(samples), said, asked.signal)
      if (mine !== attempt) return
      void dropRecording(recording.place)
      kept = null
      const written = write(recording.place, text)
      if (place() !== recording.place) return rest()
      done.value = { ...written, model: name }
      state.value = "written"
    } catch (error) {
      if (mine !== attempt) return
      const code = failureOf(error)
      const lost = code === "silent"
      if (lost) void dropRecording(recording.place)
      if (place() !== recording.place) return rest()
      if (lost) kept = null
      fail(code, { detail: apiErrorDetail(error), kept: !lost })
    }
  }

  /** Nothing goes on; a recording that waits in this conversation is shown. */
  async function rest() {
    state.value = "idle"
    problem.value = null
    kept = null
    const at = place()
    const found = at && (await keptRecording(at))
    if (!found?.samples || place() !== at || state.value !== "idle") return
    kept = { ...found, place: at }
    fail("waits", { kept: true })
  }

  const retry = () => kept?.samples && writeDown()

  /** Leave the line over the box; a recording that was not written down is deleted. */
  async function dismiss() {
    const isDropped = hasRecording.value || state.value === "dropped"
    if (isDropped && kept) await dropRecording(kept.place)
    done.value = null
    await rest()
  }

  function undo() {
    done.value?.undo()
    void dismiss()
  }

  // A recording of a page that was closed or reloaded waits in its conversation.
  watch(
    place,
    (at) => {
      if (["opening", "recording"].includes(state.value)) return void stop()
      if (state.value !== "writing" && kept?.place !== at) void rest()
    },
    { immediate: true },
  )
  // The text that was written stands no more: it was sent or changed.
  watch(
    () => state.value === "written" && done.value?.stands(),
    (stands, before) => before && !stands && state.value === "written" && dismiss(),
  )

  const leave = () => void stop()
  onDeactivated(leave)
  onBeforeUnmount(leave)

  const self = {
    state,
    problem,
    seconds,
    levels,
    hasRecording,
    done,
    busy: computed(() => ["opening", "recording"].includes(state.value)),
    start,
    stop,
    cancel,
    retry,
    dismiss,
    undo,
    /** Show a recording that waits here since it could not be written down. */
    showKept: () => (state.value === "idle" || problem.value?.code === "waits") && rest(),
    toggle: () => (["opening", "recording"].includes(state.value) ? stop() : start()),
  }
  return self
}
