/**
 * The work of a session for the phone's Jobs sheet: what runs now, and what
 * finished in the conversations the chat store holds. Pure functions.
 *
 * A job is `{ id, name, sub, tab, state, startedAt, duration, cancelling, waitingFor, part }`:
 * `sub` marks a sub-agent, `state` is "running", "done", "error", "stopped"
 * or "notStarted", `part` is the call in its conversation, when that is loaded.
 */

import { callText } from "@/state/waiting/approval"

const MAX_FINISHED = 40
/** A direct call that took this many seconds counts as a job of its own. */
const LONG_CALL = 10
const LABEL = /\[[0-9a-f]{6}\]$/i
const STATES = { error: "error", interrupted: "stopped" }

/** The label a background result names its job by: `python[8638b3]` for `python_8638b32d`. */
function labelOf(id) {
  const at = id.lastIndexOf("_")
  return at < 0 ? id : `${id.slice(0, at)}[${id.slice(at + 1, at + 7)}]`
}

function callsOf(messages = []) {
  const calls = []
  const delivered = new Set()
  for (const message of messages) {
    if (message.role === "bg_result") {
      for (const name of [message.jobId, ...(message.labels || [])]) delivered.add(name)
    }
    for (const part of message.parts || []) {
      if (part.type === "tool" && part.jobId) calls.push(part)
    }
  }
  return { calls, delivered }
}

function endState(part) {
  if (part.stopped) return "stopped"
  if (part.notStarted) return "notStarted"
  return STATES[part.status] || "done"
}

function finishedJob(part, tab) {
  return {
    id: part.jobId,
    name: part.name,
    sub: part.kind === "subagent",
    tab,
    state: endState(part),
    startedAt: part.startedAt || 0,
    duration: part.duration ?? null,
    cancelling: false,
    part,
  }
}

function runningJob(id, job, part) {
  return {
    id,
    name: part?.name || String(job.name || id).replace(LABEL, ""),
    sub: job.type === "subagent" || part?.kind === "subagent",
    tab: job.tab || "",
    state: "running",
    startedAt: job.startedAt || 0,
    duration: null,
    cancelling: !!job.cancelling,
    waitingFor: job.waitingFor || null,
    part,
  }
}

const newestFirst = (a, b) => b.startedAt - a.startedAt

/**
 * `{ running, finished }`, newest first. Finished are sub-agents, what ran in
 * the background and direct calls that took long; not every small call.
 */
export function jobList(chat) {
  const running = chat.runningJobs || {}
  const parts = {}
  const finished = []
  for (const [tab, messages] of Object.entries(chat.messagesByTab || {})) {
    const { calls, delivered } = callsOf(messages)
    for (const part of calls) {
      parts[part.jobId] = part
      if (running[part.jobId] || part.status === "running") continue
      const beside = delivered.has(part.jobId) || delivered.has(labelOf(part.jobId))
      if (part.kind === "subagent" || beside || part.duration >= LONG_CALL)
        finished.push(finishedJob(part, tab))
    }
  }
  return {
    // Calls of one answer begin in the same moment: the later one is the newer.
    running: Object.entries(running)
      .reverse()
      .map(([id, job]) => runningJob(id, job, parts[id]))
      .sort(newestFirst),
    finished: finished.reverse().sort(newestFirst).slice(0, MAX_FINISHED),
  }
}

/** One job by id, whatever its kind and length, or null. */
export function findJob(chat, id) {
  let found = null
  for (const [tab, messages] of Object.entries(chat.messagesByTab || {})) {
    const part = callsOf(messages).calls.find((call) => call.jobId === id)
    if (part) found = { part, tab }
  }
  const job = chat.runningJobs?.[id]
  if (job) return runningJob(id, job, found?.part)
  return found && finishedJob(found.part, found.tab)
}

/** What a call was given, as text: a value alone, several by name. */
export function jobText(part) {
  const args = part?.args
  if (!args || typeof args !== "object") return String(args || "")
  return callText(
    Object.entries(args)
      .filter(([, value]) => value != null && value !== "")
      .map(([name, value]) => ({
        name,
        value: typeof value === "string" ? value : JSON.stringify(value),
      })),
  )
}

/** The first line of what a call was given. */
export function jobLine(part) {
  const text = jobText(part)
  return text.split("\n").find((line) => line.trim()) || ""
}

/** Seconds as "0.4s", "42s", "3m 5s"; "" when unknown. */
export function durationLabel(seconds) {
  if (seconds == null) return ""
  if (seconds < 10) return `${seconds.toFixed(1)}s`
  const whole = Math.round(seconds)
  return whole < 60 ? `${whole}s` : `${Math.floor(whole / 60)}m ${whole % 60}s`
}
