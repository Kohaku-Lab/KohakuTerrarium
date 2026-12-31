import { computed, onBeforeUnmount, onDeactivated, ref, shallowRef, watch } from "vue"

import { browserRecognizers } from "@/features/voice/recognizers"
import { dropRecording, keepRecording, keptRecording } from "@/platform/prefs/keptRecordings"
import { aboutFailure, failureOf } from "@/features/voice/hearing/failure"
import { clientChosen, currentClient } from "@/features/voice/hearing/client"
import { hearWith, sourceAt, startDictation } from "@/features/voice/hearing/hearWith"
import { hearingModel, lookForModel } from "@/features/voice/hearing/model"
import { leaveMicrophone, takeMicrophone } from "@/features/voice/microphone/holder"
import { microphoneProblem, openMicrophone, reasonOf } from "@/features/voice/microphone/microphone"
import { joined, RATE, secondsOf } from "@/features/voice/microphone/sound"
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
  /** Words heard so far of the recording under way, shown over the box and never put in it. */
  const preview = ref("")
  /** What is or was recorded: `{ place, samples, names, language, at }`. */
  let kept = null
  let microphone = null
  let pieces = []
  let sampleCount = 0
  let attempt = 0
  /** Whether to begin once the conversation is open. */
  let early = false
  let asked = null
  /** Closing the microphone is shared so `stop` and `cancel` meet on one close. */
  let closing = null
  /** Live stream of the recording under way: its `engine.live` and handle once begun. */
  let liveFn = null
  let live = null
  const done = shallowRef(null)
  /** The source the recording under way began with, `{ kind, selector?, label? }`. */
  const bound = shallowRef(null)
  /** The source of one retry only, chosen by the user; it is cleared as it is used. */
  let oneShot = null

  const hasRecording = computed(() => state.value === "failed" && problem.value?.kept === true)

  function fail(code, { detail = "", minutes = 0, kept = false } = {}) {
    problem.value = { code, detail, minutes, kept }
    state.value = "failed"
  }

  /** Where the next retry of the waiting recording goes: its own source, or for an old record the choice now. */
  const retrySource = computed(() => {
    if (!kept || !["failed", "dropped"].includes(state.value)) return null
    return kept.model ?? sourceAt(clientChosen.value)
  })

  /** Whether a plain retry would cross the choice made in this browser. */
  const retryBlocked = computed(() => retrySource.value?.kind === "server" && !!clientChosen.value)

  /** Other destinations for this one recording, which leave the choice in this browser as it is. */
  const retryOptions = computed(() => {
    const waiting = retrySource.value
    if (!kept?.samples || !waiting) return []
    const chosen = clientChosen.value
    const options = []
    if (waiting.kind === "client" || chosen)
      options.push({ kind: "server", source: { kind: "server" } })
    if (chosen && (waiting.kind !== "client" || waiting.selector !== chosen.selector))
      options.push({ kind: "client", source: sourceAt(chosen), label: chosen.label })
    return options
  })

  /** Let go of the live stream's handle and preview without touching `asked`. */
  function endLive() {
    live = null
    liveFn = null
    preview.value = ""
  }

  function begin(at, model, stream) {
    endLive()
    pieces = []
    seconds.value = 0
    levels.value = []
    sampleCount = 0
    bound.value = model
    kept = { place: at, ...names(), language: languageSaid(), at: Date.now(), model }
    liveFn = stream
    asked = new AbortController()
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
    let stream = null
    if (client) {
      const engine = await browserRecognizers.load(client.selector)
      if (mine !== attempt) return
      if (!engine) {
        leaveMicrophone(stop)
        return fail("client_missing", { detail: client.label })
      }
      if (typeof engine.live === "function") stream = engine.live
    } else {
      void lookForModel()
    }
    try {
      // Cancelling invalidates recognition, but the microphone still delivers its tail.
      let recording
      const opened = await openMicrophone({
        heard: (samples, level) => recording && recording === kept && take(samples, level),
        lost: () => mine === attempt && stop(),
      })
      if (mine !== attempt) return void opened.close()
      microphone = opened
      begin(at, sourceAt(client), stream)
      recording = kept
      state.value = "recording"
    } catch (error) {
      leaveMicrophone(stop)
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
    sampleCount += samples.length
    seconds.value = sampleCount / RATE
    levels.value = [...levels.value, level].slice(-LEVELS)
    if (!liveFn || asked.signal.aborted) return
    if (!live && seconds.value >= SHORTEST_S) {
      const controller = asked
      live = startDictation(
        liveFn,
        kept.model,
        { language: kept.language, names: kept.names },
        pieces,
        controller.signal,
        (text) => {
          if (asked === controller && kept?.place === place()) preview.value = text
        },
      )
    }
    live?.notify()
  }

  /** Close the microphone; its tail is in `kept.samples` and `pieces` before it resolves. */
  function close() {
    if (closing) return closing
    const open = microphone
    const current = kept
    const list = pieces
    microphone = null
    leaveMicrophone(stop)
    const work = Promise.resolve(open?.close())
      .catch(() => {})
      .then(() => {
        if (open && current) current.samples = joined(list)
        if (pieces === list) pieces = []
      })
      .finally(() => {
        if (closing === work) closing = null
      })
    closing = work
    return work
  }

  /** End the recording and have it written down. */
  async function stop() {
    if (state.value === "opening") return cancel()
    if (state.value !== "recording" || (!microphone && !closing)) return
    const mine = attempt
    await close()
    if (mine !== attempt || state.value !== "recording") return
    if (secondsOf(kept.samples) < SHORTEST_S) return rest()
    void keepRecording(kept.place, kept)
    await writeDown(live)
  }

  /** End what goes on: an open recording can still be got back with `retry`. */
  async function cancel() {
    early = false
    const mine = ++attempt
    asked?.abort()
    endLive()
    if (state.value === "recording" && (microphone || closing)) {
      await close()
      if (mine !== attempt || state.value !== "recording") return
      if (secondsOf(kept.samples) < SHORTEST_S) return rest()
      state.value = "dropped"
      return
    }
    state.value = state.value === "writing" && kept ? "dropped" : "idle"
  }

  /** Write the waiting recording down whole, or finish its live stream when `stream` is given. */
  async function writeDown(stream = null) {
    const mine = ++attempt
    const recording = kept
    const chosen = currentClient()
    const boundSource = recording.model ?? sourceAt(chosen)
    const explicit = oneShot
    oneShot = null
    const source = explicit ?? boundSource
    if (source.kind === "server" && chosen && !explicit) {
      if (place() !== recording.place) return rest()
      return fail("model_changed", { detail: chosen.label, kept: true })
    }
    state.value = "writing"
    problem.value = null
    if (!stream) {
      asked?.abort()
      endLive()
      asked = new AbortController()
    }
    const controller = asked
    const { signal } = controller
    let heard = false
    try {
      const { samples, ...said } = recording
      const { text, name } = stream
        ? await stream.finish()
        : await hearWith(source, samples, said, signal)
      if (mine !== attempt || signal.aborted) return
      heard = true
      const written = write(recording.place, text)
      void dropRecording(recording.place, recording.at)
      kept = null
      if (place() !== recording.place) return rest()
      done.value = { ...written, model: name }
      state.value = "written"
    } catch (error) {
      if (mine !== attempt || signal.aborted) return
      const code = heard ? "failed" : failureOf(error)
      const lost = code === "silent"
      if (lost) void dropRecording(recording.place, recording.at)
      if (place() !== recording.place) return rest()
      if (lost) kept = null
      fail(code, { ...aboutFailure(error), kept: !lost })
    } finally {
      if (asked === controller) endLive()
    }
  }

  /** Nothing goes on; a recording that waits in this conversation is shown. */
  async function rest() {
    endLive()
    state.value = "idle"
    problem.value = null
    kept = null
    const at = place()
    const found = at && (await keptRecording(at))
    if (!found?.samples || place() !== at || state.value !== "idle") return
    kept = { ...found, place: at }
    fail("waits", { kept: true })
  }

  const retry = () => {
    if (!kept?.samples) return
    oneShot = null
    return writeDown()
  }

  /** Retry the waiting recording through `source` once; the choice kept in this browser stays. */
  function retryWith(source) {
    if (!kept?.samples || !source) return
    oneShot = source
    return writeDown()
  }

  /** Leave the line over the box; a recording that was not written down is deleted. */
  async function dismiss() {
    const isDropped = hasRecording.value || state.value === "dropped"
    if (isDropped && kept) await dropRecording(kept.place, kept.at)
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
      preview.value = ""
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
    preview,
    get canPreview() {
      return !!liveFn && kept?.place === place()
    },
    hasRecording,
    done,
    bound,
    busy: computed(() => ["opening", "recording"].includes(state.value)),
    start,
    stop,
    cancel,
    retry,
    retryWith,
    retrySource,
    retryBlocked,
    retryOptions,
    dismiss,
    undo,
    /** Show a recording that waits here since it could not be written down. */
    showKept: () => (state.value === "idle" || problem.value?.code === "waits") && rest(),
    toggle: () => (["opening", "recording"].includes(state.value) ? stop() : start()),
  }
  return self
}
