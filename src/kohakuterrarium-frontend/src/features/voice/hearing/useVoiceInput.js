import { computed, onBeforeUnmount, onDeactivated, ref, shallowRef, watch } from "vue"

import { browserRecognizers } from "@/features/voice/recognizers"
import { voiceAPI } from "@/platform/api/voice"
import { dropRecording, keepRecording, keptRecording } from "@/platform/prefs/keptRecordings"
import { aboutFailure, failureOf } from "@/features/voice/hearing/failure"
import { currentClient } from "@/features/voice/hearing/client"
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
 * until it is open, which a press waits for; `names()` is what the user may say there, `{ names, folder }`; `write(place, text)` puts the text into
 * the box and gives `{ undo, stands }`.
 *
 * `state` is `idle`, `opening`, `recording`, `writing`, `failed`, `dropped` or `written`; `problem`
 * says why nothing was heard: `{ code, detail, minutes }`. A recording stays until it is written down or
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
  /** Whether to begin once the conversation is open. */
  let early = false
  let asked = null
  const done = shallowRef(null)
  /** The source the recording under way began with, `{ kind, selector?, label? }`. */
  const bound = shallowRef(null)

  const hasRecording = computed(() => state.value === "failed" && problem.value?.kept === true)

  function fail(code, { detail = "", minutes = 0, kept = false } = {}) {
    problem.value = { code, detail, minutes, kept }
    state.value = "failed"
  }

  /** What a recording is written down by: the recognizer of this browser, or the model of KT. */
  function sourceAt(client) {
    return client
      ? { kind: "client", selector: client.selector, label: client.label }
      : { kind: "server" }
  }

  function begin(at, model) {
    pieces = []
    seconds.value = 0
    levels.value = []
    bound.value = model
    kept = { place: at, ...names(), language: languageSaid(), at: Date.now(), model }
  }

  async function start() {
    if (["opening", "recording", "writing"].includes(state.value)) return
    const at = place()
    if (!at) {
      early = true
      problem.value = null
      state.value = "opening"
      return
    }
    takeMicrophone(stop)
    stopReading()
    const client = currentClient()
    if (phoneListens() && !hearingModel.value && !client) {
      const looked = ++attempt
      state.value = "opening"
      if (!(await lookForModel()) && looked === attempt) return hearByPhone(at)
      if (looked !== attempt) return
    }
    const here = microphoneProblem()
    if (here) return fail(here)
    const mine = ++attempt
    state.value = "opening"
    problem.value = null
    done.value = null
    if (client) {
      const engine = await browserRecognizers.load(client.selector)
      if (mine !== attempt) return
      if (!engine) return fail("client_missing", { detail: client.label })
    } else {
      void lookForModel()
    }
    try {
      const opened = await openMicrophone({
        heard: (samples, level) => mine === attempt && take(samples, level),
        lost: () => mine === attempt && stop(),
      })
      if (mine !== attempt) return void opened.close()
      microphone = opened
      begin(at, sourceAt(client))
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
    early = false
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
    const chosen = currentClient()
    const source = recording.model ?? sourceAt(chosen)
    if (source.kind === "server" && chosen) {
      if (place() !== recording.place) return rest()
      return fail("model_changed", { detail: chosen.label, kept: true })
    }
    state.value = "writing"
    problem.value = null
    asked = new AbortController()
    try {
      const { samples, ...said } = recording
      let text, name
      if (source.kind === "client") {
        const engine = await browserRecognizers.load(source.selector)
        if (mine !== attempt) return
        if (!engine) {
          if (place() !== recording.place) return rest()
          return fail("client_missing", { detail: source.label, kept: true })
        }
        text = await engine({
          samples: samples.slice(),
          language: said.language,
          signal: asked.signal,
        })
        name = source.label
      } else {
        ;({ text, name } = await voiceAPI.hear(toWav(samples), said, asked.signal))
      }
      if (mine !== attempt) return
      if (typeof text !== "string") throw new TypeError("Voice recognizer must return text")
      if (!text.trim()) {
        void dropRecording(recording.place)
        if (place() !== recording.place) return rest()
        kept = null
        return fail("silent")
      }
      const written = write(recording.place, text)
      void dropRecording(recording.place)
      kept = null
      if (place() !== recording.place) return rest()
      done.value = { ...written, model: name }
      state.value = "written"
    } catch (error) {
      if (mine !== attempt) return
      if (source.kind === "client") {
        if (place() !== recording.place) return rest()
        return fail("client_failed", {
          detail: String(error?.message || error || ""),
          kept: true,
        })
      }
      const code = failureOf(error)
      const lost = code === "silent"
      if (lost) void dropRecording(recording.place)
      if (place() !== recording.place) return rest()
      if (lost) kept = null
      fail(code, { ...aboutFailure(error), kept: !lost })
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
      if (early) {
        early = false
        state.value = "idle"
        return void start()
      }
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
    bound,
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
