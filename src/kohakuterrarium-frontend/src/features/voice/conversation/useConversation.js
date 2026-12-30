import { computed, onBeforeUnmount, onDeactivated, ref, shallowRef, watch } from "vue"

import { dropRecording, keepRecording } from "@/platform/prefs/keptRecordings"
import { followVoice } from "@/features/voice/conversation/pauses"
import { isEcho, joinPieces, openEnded } from "@/features/voice/conversation/said"
import { keepAwake } from "@/features/voice/conversation/keepAwake"
import { talking } from "@/features/voice/conversation/talking"
import { aboutFailure, failureOf } from "@/features/voice/hearing/failure"
import { currentClient } from "@/features/voice/hearing/client"
import { hearWith, sourceAt, vocabulary } from "@/features/voice/hearing/hearWith"
import { hearsNear, lookForModel } from "@/features/voice/hearing/model"
import { browserRecognizers } from "@/features/voice/recognizers"
import { leaveMicrophone, takeMicrophone } from "@/features/voice/microphone/holder"
import { microphoneProblem, openMicrophone, reasonOf } from "@/features/voice/microphone/microphone"
import { joined, secondsOf } from "@/features/voice/microphone/sound"
import { languageSaid, pauseThatEnds } from "@/features/voice/prefs"
import {
  goOnReading,
  holdReading,
  justRead,
  reading,
  stopReading,
} from "@/features/voice/reading/reader"

/** After so long without a word from anybody the microphone is closed. */
const NOBODY_MS = 5 * 60 * 1000
const LOOK_MS = 5000
const LEVELS = 28
/** So long a piece goes to a service that counts requests; most sentences are one. */
const WHOLE_S = 8
/** What is being said is shown before its end by a model that is near: when it is so long, and so often. */
const SHOWN_FROM_S = 1.2
const SHOWN_EVERY_MS = 2000

/** Ends the conversation that goes on in this page. */
let endCurrent = null

/**
 * Talking with one conversation: what is said appears in its message box and is sent after a
 * pause; its answers are read (`useReadAnswers`), until somebody speaks.
 *
 * `place()` is the key of the conversation's draft, "" until it is open, which `open` waits for,
 * `at()` its `{ chat, tab }`, `names()` what
 * the user may say there; `write(place, text)` puts text into the box and gives
 * `{ again, stands, undo }`,
 * `send()` sends the box.
 *
 * `state` is `off`, `opening`, `open`, `paused` or `failed`; `reason` says why it is paused:
 * `asked`, `away`, `nobody`; `problem` why it failed, as with `useVoiceInput`.
 */
export function useConversation({ place, at, names, write, send }) {
  const state = ref("off")
  const reason = ref("")
  const problem = shallowRef(null)
  const speaks = ref(false)
  const levels = ref([])
  /** The source the microphone opened with, `{ kind, selector?, label? }`, null while off. */
  const bound = shallowRef(null)
  let words = null
  /** The pieces that are not written down yet, the first of them under way. */
  const waiting = shallowRef([])
  let microphone = null
  let ear = null
  let round = 0
  let writing = null
  /** Whether to begin once the conversation is open. */
  let early = false
  let asked = null
  /** What was said since the last message: its texts, and how they stand in the box. */
  let texts = []
  let written = null
  let finished = true
  /** The look at a sentence that goes on: how it is ended, and when it began. */
  let looking = null
  let lookedAt = 0
  let overReading = false
  let echoes = 0
  let here = ""
  /** Whether the browser keeps what could not be written down. */
  let saved = false
  /** When the recording that waits in the browser was kept, null when none waits. */
  let keptAt = null
  let lastWord = 0
  let watchman = null

  const on = computed(() => state.value !== "off")

  async function open() {
    if (["opening", "open"].includes(state.value)) return
    const key = place()
    if (!key) {
      early = true
      problem.value = null
      state.value = "opening"
      return
    }
    if (endCurrent !== end) endCurrent?.()
    endCurrent = end
    const mine = ++round
    here = key
    problem.value = null
    reason.value = ""
    // Pausing and retrying keep the route of this conversation until End.
    bound.value ??= sourceAt(currentClient())
    const source = bound.value
    state.value = "opening"
    if (source.kind === "client") {
      const engine = await browserRecognizers.load(source.selector)
      if (mine !== round) return
      if (!engine) return blockedOpen("client_missing", source.label)
    }
    takeMicrophone(taken)
    const missing = microphoneProblem()
    if (missing) return fail(missing)
    talking.value = at()
    const known = source.kind === "server" ? lookForModel() : null
    try {
      const opened = await openMicrophone({
        heard: (samples, level) => mine === round && hear(samples, level),
        lost: () => mine === round && pause("away"),
      })
      if (mine !== round) return void opened.close()
      microphone = opened
      if (known) await known
      if (mine !== round) return
    } catch (error) {
      if (mine !== round) return
      // The app of a phone was left before anything was heard.
      if (reasonOf(error) === "off") return pause("away")
      return fail(reasonOf(error))
    }
    if (source.kind === "client") words ??= vocabulary()
    const slow = source.kind === "client" || !hearsNear.value
    ear = followVoice({ pause: pauseThatEnds.value, ...(slow && { whole: WHOLE_S }) })
    ear.over(!!reading.value)
    state.value = "open"
    lastWord = Date.now()
    keepAwake(true)
    watchman = setInterval(look, LOOK_MS)
    if (waiting.value.length) writeDown()
  }

  /** Close the microphone; what was being said is still written down. */
  function close() {
    round++
    early = false
    clearInterval(watchman)
    keepAwake(false)
    leaveMicrophone(taken)
    const last = ear?.end() || []
    ear = null
    void microphone?.close()
    microphone = null
    levels.value = []
    last.forEach(happened)
    finished = true
  }

  function pause(why = "asked") {
    if (!["opening", "open"].includes(state.value)) return
    state.value = "paused"
    reason.value = why
    close()
  }
  const taken = () => pause()

  function blockedOpen(code, detail) {
    if (!waiting.value.length) return fail(code, { detail })
    asked?.abort()
    return keep(code, { detail })
  }

  function fail(code, { detail = "", minutes = 0, kept = false } = {}) {
    problem.value = { code, detail, minutes, kept }
    state.value = "failed"
    close()
    goOnReading()
  }

  /** End it. What was said and not sent stays in the box, and a recording that waits in the browser. */
  function end() {
    if (!on.value) return
    state.value = "off"
    close()
    asked?.abort()
    stopLooking()
    waiting.value = []
    texts = []
    written = null
    saved = false
    keptAt = null
    bound.value = null
    words = null
    writing = null
    problem.value = null
    if (endCurrent !== end) return
    endCurrent = null
    talking.value = null
    stopReading()
  }

  function hear(samples, level) {
    if (state.value !== "open") return
    levels.value = [...levels.value, level].slice(-LEVELS)
    ear.take(samples).forEach(happened)
    void lookAhead()
  }

  /** Show what is being said before it has ended; what is handed over later replaces it. */
  async function lookAhead() {
    const source = bound.value
    if (
      !source ||
      source.kind === "client" ||
      !hearsNear.value ||
      looking ||
      waiting.value.length ||
      !speaks.value
    )
      return
    if (Date.now() - lookedAt < SHOWN_EVERY_MS) return
    const samples = ear.soFar()
    if (!samples || secondsOf(samples) < SHOWN_FROM_S) return
    lookedAt = Date.now()
    const mine = (looking = new AbortController())
    try {
      const { text } = await hearWith(source, samples, aboutIt(), mine.signal)
      if (mine.signal.aborted || !text.trim() || comesBack(text)) return
      // The user types meanwhile: only the whole of it is added.
      if (written && !written.stands()) return
      show([...texts, openEnded(text.trim())])
    } catch {
      /* The whole of it is written down later. */
    } finally {
      if (looking === mine) looking = null
    }
  }
  function stopLooking() {
    looking?.abort()
    looking = null
  }
  const aboutIt = () => ({ ...names(), language: languageSaid() })
  const comesBack = (text) => overReading && isEcho(text, justRead(), { strict: echoes > 0 })

  function happened({ kind, samples }) {
    lastWord = Date.now()
    if (kind === "began") {
      speaks.value = true
      finished = false
      overReading = !!reading.value
      holdReading()
    } else if (kind === "piece") {
      stopLooking()
      waiting.value = [...waiting.value, { samples }]
      if (waiting.value.length === 1) void writeDown()
    } else {
      speaks.value = false
      finished = true
      void settle()
    }
  }

  function writeDown() {
    if (writing || !bound.value || state.value === "off") return
    const task = drain(bound.value)
    writing = task
    task.finally(() => {
      if (writing !== task) return
      writing = null
      // Another sentence may have ended while the previous send was pending.
      if (["open", "paused"].includes(state.value) && waiting.value.length) writeDown()
    })
  }

  async function drain(source) {
    while (waiting.value.length && state.value !== "failed") {
      // What has come together goes as one; an answer that comes back is told by its piece.
      const pieces = overReading ? waiting.value.slice(0, 1) : waiting.value
      asked = new AbortController()
      const { signal } = asked
      let heard = false
      try {
        const { text } = await hearWith(
          source,
          joined(pieces.map((one) => one.samples)),
          aboutIt(),
          signal,
          words,
        )
        if (signal.aborted) return
        heard = true
        add(text)
      } catch (error) {
        if (signal.aborted) return
        const code = heard ? "failed" : failureOf(error)
        if (code !== "silent") return keep(code, aboutFailure(error))
      }
      waiting.value = waiting.value.slice(pieces.length)
    }
    if (saved && !waiting.value.length) {
      saved = false
      const at = keptAt
      keptAt = null
      void dropRecording(here, at)
    }
    return settle()
  }

  /** The pieces wait here and in the browser until they can be written down. */
  function keep(code, about) {
    fail(code, { ...about, kept: true })
    saved = true
    const samples = joined(waiting.value.map((one) => one.samples))
    const model = bound.value || sourceAt(currentClient())
    const recording = { place: here, samples, ...aboutIt(), model, at: Date.now() }
    keptAt = recording.at
    void keepRecording(here, recording)
  }

  function add(text) {
    if (comesBack(text)) return void echoes++
    if (!text.trim()) return
    // Somebody spoke: what was being read has been answered.
    if (!texts.length) stopReading()
    const next = [...texts, text.trim()]
    show(next)
    texts = next
  }

  /** Let the box hold `pieces`; where the user changed what stood there, the last one is added. */
  function show(pieces) {
    if (written?.again(joinPieces(pieces))) return
    written = write(here, written ? pieces.at(-1) : joinPieces(pieces))
  }

  /** Send what was said once all of it stands there; when it was nothing, reading goes on. */
  async function settle() {
    if (!finished || waiting.value.length || state.value === "failed") return
    if (!texts.length) {
      written?.undo()
      written = null
      return goOnReading()
    }
    if (state.value !== "open") return
    texts = []
    written = null
    lastWord = Date.now()
    await send()
  }

  function look() {
    if (reading.value || waiting.value.length || speaks.value) lastWord = Date.now()
    if (Date.now() - lastWord > NOBODY_MS) pause("nobody")
  }

  watch(
    () => !!reading.value,
    (now) => ear?.over(now),
  )
  watch(place, () => {
    if (!early) return end()
    early = false
    state.value = "off"
    void open()
  })
  const hidden = () => document.visibilityState === "hidden" && pause("away")
  document.addEventListener("visibilitychange", hidden)
  onDeactivated(end)
  onBeforeUnmount(() => {
    document.removeEventListener("visibilitychange", hidden)
    end()
  })

  return {
    state,
    reason,
    problem,
    speaks,
    levels,
    bound,
    on,
    writing: computed(() => waiting.value.length > 0),
    toggle: () => (on.value ? end() : open()),
    open,
    pause,
    end,
  }
}
