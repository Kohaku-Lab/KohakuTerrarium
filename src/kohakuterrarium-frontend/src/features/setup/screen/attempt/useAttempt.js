/** One attempt to connect a model: what it has done so far, and how it ended. */

import { onScopeDispose, reactive, shallowRef } from "vue"

import { connectEvents, followEvents, setupAPI } from "@/state/setup/setupApi"

const AGAIN_MS = 1000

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

const ENDS = ["done", "problem", "models"]

/**
 * `state` follows the attempt; `onDone(event)` runs when a model has answered. The attempt is
 * the host's: it goes on while the page is away, and is read again from its beginning. `onLost`
 * runs when the host has none any more.
 */
export function useAttempt(onDone, onLost) {
  const state = reactive(empty())
  const request = shallowRef(null)
  let name = ""
  let abort = null

  /** Ask for `next`; the host ends an attempt that still runs. */
  const run = (next) => read(next, (signal) => connectEvents(next, signal))

  /** Show the attempt `there`, `{id, request}`; its key stayed at the host. */
  const attach = (there) => read({ ...there.request, after: there.id }, followEvents)

  async function read(shown, open) {
    leave()
    request.value = shown
    state.running = true
    name = shown.after || ""
    const mine = (abort = new AbortController())
    try {
      while (abort === mine) {
        const last = await readOnce(open, mine)
        if (abort !== mine || ENDS.includes(last?.type)) return
        // The line was cut, as when a phone puts the page to sleep.
        await new Promise((resolve) => setTimeout(resolve, AGAIN_MS))
        if (abort !== mine) return
        Object.assign(state, empty(), { running: true })
        open = followEvents
      }
    } catch (error) {
      if (abort !== mine) return
      if (error.status === 404 && name) await onLost?.()
      else state.error = error?.message || String(error)
    } finally {
      if (abort === mine) {
        state.running = false
        state.signIn = null
        abort = null
      }
    }
  }

  /** The last event that arrived; an error only for what the host refuses. */
  async function readOnce(open, mine) {
    let last = null
    try {
      for await (const event of open(mine.signal)) {
        if (abort !== mine) return null
        last = event
        take(event)
        if (event.type === "done") await onDone(event)
      }
    } catch (error) {
      if (error.status || !name) throw error
    }
    return last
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

  /** Read no more; the attempt goes on. */
  function leave() {
    abort?.abort()
    abort = null
    Object.assign(state, empty())
  }

  /** Stop it, or put away how it ended, and forget what was shown. */
  function cancel() {
    leave()
    // One that cannot be told so ends by itself, or is shown again.
    if (name) setupAPI.endAttempt(name).catch(() => {})
  }

  const sendCode = (code) => setupAPI.code(name, code)

  onScopeDispose(leave)
  return { state, request, run, attach, cancel, sendCode }
}
