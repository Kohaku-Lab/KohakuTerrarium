/**
 * Pure rows for the v2 Debug tab. Events are the chat store's messages
 * across every conversation; trace rows are the tool / sub-agent parts of
 * one conversation; log rows are lines of the log stream. Each builder is
 * one pass over its input; filters are one pass over the rows.
 */

import { toRaw } from "vue"

import { tabLabel } from "@/state/sessions/members/creatureKeys"

function toMs(ts) {
  if (typeof ts === "number") return ts
  const ms = ts ? Date.parse(ts) : NaN
  return Number.isFinite(ms) ? ms : 0
}

/** Short one-line preview of a chat message. */
export function eventPreview(m) {
  if (!m) return ""
  if (typeof m.content === "string" && m.content) return m.content.slice(0, 200)
  if (Array.isArray(m.content)) {
    const text = m.content
      .filter((p) => p?.type === "text")
      .map((p) => p.text || "")
      .join(" ")
    if (text) return text.slice(0, 200)
  }
  if (Array.isArray(m.parts)) {
    const out = []
    for (const p of m.parts) {
      if (p?.type === "text" && p.content) out.push(p.content)
      else if (p?.type === "tool") out.push(`⚙ ${p.name}`)
      if (out.join(" ").length > 200) break
    }
    if (out.length) return out.join(" ").slice(0, 200)
  }
  if (m.summary) return String(m.summary).slice(0, 200)
  return ""
}

export function eventKind(m) {
  return m?.role || m?.type || "?"
}

/** Whether it is the opening of an answer into which nothing was ever written. */
function saysNothing(m) {
  return m?.role === "assistant" && !m.content && !m.summary && !m.parts?.length
}

const _eventRowCache = new WeakMap()

/**
 * Every message of every conversation as {key, tab, kind, ts, preview, message},
 * newest first; `tab` is the conversation's display label (`rootName` for the
 * privileged node's "root" key). Messages without a timestamp keep their
 * conversation order. Only each conversation's last message is read tracked,
 * so a streaming reply keeps its preview live; older rows are built once per
 * message and reused.
 */
export function eventRows(messagesByTab = {}, rootName = null) {
  const rows = []
  let seq = 0
  for (const [tabKey, tracked] of Object.entries(messagesByTab)) {
    const tab = tabLabel(tabKey, rootName)
    const list = tracked || []
    const last = list.length - 1
    toRaw(list).forEach((m, i) => {
      const key = `${tabKey}:${m.id ?? seq}`
      const order = seq++
      if (i === last) {
        const live = list[i]
        rows.push({
          key,
          tab,
          kind: eventKind(live),
          ts: toMs(live.timestamp),
          seq: order,
          preview: eventPreview(live),
          message: m,
        })
        return
      }
      if (saysNothing(m)) return
      let row = _eventRowCache.get(m)
      if (!row || row.key !== key || row.seq !== order || row.tab !== tab) {
        row = {
          key,
          tab,
          kind: eventKind(m),
          ts: toMs(m.timestamp),
          seq: order,
          preview: eventPreview(m),
          message: m,
        }
        _eventRowCache.set(m, row)
      }
      rows.push(row)
    })
  }
  rows.sort((a, b) => b.ts - a.ts || b.seq - a.seq)
  return rows
}

/** Tool and sub-agent calls of one conversation, newest first. */
export function traceRows(messages = []) {
  const rows = []
  for (const m of messages) {
    for (const p of m?.parts || []) {
      if (p?.type !== "tool") continue
      rows.push({
        key: p.id || `${p.name}:${rows.length}`,
        name: p.name || "?",
        kind: p.kind || "tool",
        status: p.status || "",
        ts: toMs(p.startedAt),
        preview: typeof p.result === "string" ? p.result.slice(0, 160) : "",
        part: p,
      })
    }
  }
  return rows.reverse()
}

// What only says that a request or a turn began or ended, and text that its message has too.
const RUN_NOISE = new Set([
  "processing_start",
  "processing_end",
  "assistant_round_start",
  "text_chunk",
  "cache_stats",
  "turn_token_usage",
])
const RUN_KINDS = {
  agent_attached: "prompt",
  user_message: "user",
  assistant_message: "assistant",
  tool_call: "tool",
  tool_result: "result",
  token_usage: "tokens",
}

function recordedText(event) {
  const content = event.message?.content ?? event.content
  return typeof content === "string"
    ? content
    : eventPreview({ content }) || event.message?.reasoning_content || ""
}

/** A message without words of its own; each call in it is a row by itself. */
function isOnlyCalls(event) {
  return (
    event.type === "assistant_message" && event.message?.tool_calls?.length && !recordedText(event)
  )
}

/** The recorded events of an agent that a plugin ran beside a creature, newest first. */
export function runRows(events = []) {
  return events
    .filter((event) => !RUN_NOISE.has(event.type) && !isOnlyCalls(event))
    .map((event) => ({
      key: `run:${event.event_id}`,
      name: event.name || "",
      kind: RUN_KINDS[event.type] || event.type,
      ts: toMs((event.ts || 0) * 1000),
      preview: runPreview(event).slice(0, 200),
      event,
    }))
    .reverse()
}

function runPreview(event) {
  if (event.type === "agent_attached") return event.system_prompt || ""
  if (event.type === "tool_call") return safeJson(event.args ?? {})
  if (event.type === "tool_result") return String(event.error || event.output || "")
  if (event.type === "token_usage") return `${event.prompt_tokens} → ${event.completion_tokens}`
  return recordedText(event) || String(event.error || event.detail || "")
}

const _logRowCache = new WeakMap()

/** Log stream lines as rows, newest last (tail order); keyed by the line's `seq`, one row object per line. */
export function logRows(lines = []) {
  return toRaw(lines).map((l, i) => {
    let row = _logRowCache.get(l)
    if (!row) {
      row = {
        key: `log:${l.seq ?? i}`,
        kind: l.level || "info",
        source: l.source || "",
        ts: l.ts || "",
        module: l.module || "",
        preview: l.text || "",
        line: l,
      }
      if (l.seq != null) _logRowCache.set(l, row)
    }
    return row
  })
}

/** Rows whose kind matches `kind` (when set) and whose text contains `query`, case-insensitive. */
export function filterRows(rows, { query = "", kind = "", source = "" } = {}) {
  const q = query.trim().toLowerCase()
  if (!q && !kind && !source) return rows
  return rows.filter((r) => {
    if (kind && r.kind !== kind) return false
    if (source && r.source !== source) return false
    if (!q) return true
    return `${r.kind} ${r.tab || ""} ${r.module || ""} ${r.name || ""} ${r.preview}`
      .toLowerCase()
      .includes(q)
  })
}

/** Who wrote the log lines in `rows`: the server, and its node process when it has one. */
export function rowSources(rows) {
  return ["server", "creatures"].filter((source) => rows.some((r) => r.source === source))
}

/** Distinct kinds present in `rows`, sorted. */
export function rowKinds(rows) {
  return [...new Set(rows.map((r) => r.kind))].filter(Boolean).sort()
}

/** Plain-JSON form of a row for the detail pane and downloads (drops reactive wrappers). */
export function rowPayload(row) {
  if (!row) return null
  if (row.message) return row.message
  if (row.part) return row.part
  if (row.line) return row.line
  if (row.event) return row.event
  return row
}

export function safeJson(value) {
  const seen = new WeakSet()
  try {
    return JSON.stringify(
      value,
      (k, v) => {
        if (v && typeof v === "object") {
          if (seen.has(v)) return "[circular]"
          seen.add(v)
        }
        return v
      },
      2,
    )
  } catch (err) {
    return String(err)
  }
}
