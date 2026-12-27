/** One attempt to connect a model: what it has done so far, and how it ended. */

import { onScopeDispose, reactive, shallowRef } from "vue"

import { connectEvents, setupAPI } from "@/state/setup/setupApi"

const empty = () => ({
  running: false,
  notices: [],
  checks: [],
  signIn: null,
  models: null,
  problem: null,
  done: null,
  error: "",
})

/** `state` follows the attempt; `onDone(event)` runs when a model has answered. */
export function useAttempt(onDone) {
  const state = reactive(empty())
  const request = shallowRef(null)
  let name = ""
  let abort = null

  /** Ask for `next`; an attempt that still runs is cancelled. */
  async function run(next) {
    cancel()
    request.value = next
    state.running = true
    const mine = (abort = new AbortController())
    try {
      for await (const event of connectEvents(next, mine.signal)) {
        if (abort !== mine) return
        take(event)
        if (event.type === "done") await onDone(event)
      }
    } catch (error) {
      if (abort === mine) state.error = error?.message || String(error)
    } finally {
      if (abort === mine) {
        state.running = false
        state.signIn = null
        abort = null
      }
    }
  }

  function take(event) {
    switch (event.type) {
      case "attempt":
        name = event.attempt
        break
      case "check":
        check(event)
        break
      case "sign_in":
        state.signIn = event
        break
      case "notice":
      case "note":
        state.notices.push(event.text.text)
        break
      case "models":
        state.models = event
        break
      case "problem":
        state.problem = event.problem
        state.checks = state.checks.filter((row) => row.done)
        break
      case "done":
        state.done = event
    }
  }

  function check({ check: id, state: now, text }) {
    if (id !== "credentials" || now === "ok") state.signIn = null
    const row = { id, done: now === "ok", text: text.text }
    const at = state.checks.findIndex((known) => known.id === id)
    if (at < 0) state.checks.push(row)
    else state.checks[at] = row
  }

  /** Stop, and forget what was shown. */
  function cancel() {
    abort?.abort()
    abort = null
    Object.assign(state, empty())
  }

  const sendCode = (code) => setupAPI.code(name, code)

  onScopeDispose(cancel)
  return { state, request, run, cancel, sendCode }
}
