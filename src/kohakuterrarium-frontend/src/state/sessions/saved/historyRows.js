/**
 * Saved-session rows for the History page: what each row shows and where a
 * resume runs.
 */

import { notBackOf } from "@/state/machines/absent"
import { extractTextPreview } from "@/state/message/multimodal"
import { plainLine } from "@/state/message/plainText"
import {
  calledBy,
  firstSaid,
  savedSessionLabel,
  writtenSummary,
} from "@/state/sessions/names/sessionLabels"
import { quotedAnswer } from "@/state/message/pressed"
import { projectLabel } from "@/state/sessions/projects/projectName"
import { dateText } from "@/platform/time/dateText"

const HOST = "_host"

/** Last path segment of a config path or working directory ("" when absent). */
export function baseName(path) {
  if (!path) return ""
  const parts = String(path)
    .replace(/[\\/]+$/, "")
    .split(/[\\/]/)
  return parts[parts.length - 1] || ""
}

/** The machine a saved session last ran on, or "" when it does not say. */
export function originNode(session) {
  return session?.on_node || session?.home_node || session?.node_id || ""
}

/**
 * Where to resume: the picked machine, else where it last ran, else the host.
 * "" for a team on several machines, each part of which goes on where it was, as
 * long as one of them is `connected` (null when that is not known).
 */
export function resumeNode(session, picked, connected = null) {
  const parts = (session?.parts || []).filter((part) => part.state !== "gone")
  const isThere = ({ node_id: node }) =>
    !node || node === HOST || !connected || connected.includes(node)
  if (!picked && parts.length > 1 && parts.some(isThere)) return ""
  return picked || originNode(session) || HOST
}

/** The running conversation of a saved session, or of any part of its team; else null. */
export function liveOf(session, liveBySavedName) {
  const names = [session.name, ...(session.parts || []).map((part) => part.name)]
  return names.map((name) => liveBySavedName.get(name)).find(Boolean) || null
}

/** Whether `line` only repeats `label` (a summary cut from that same prompt). */
function repeats(line, label) {
  const flat = (s) => s.replace(/\s+/g, " ").replace(/…$/, "").trim().toLowerCase()
  const a = flat(line || "")
  const b = flat(label || "")
  return !!a && !!b && (a === b || a.startsWith(b))
}

/**
 * Whether a saved session runs now: `running`, `crashed` (the server went
 * down under it), `shutdown` (the server was stopped), `coming` (the server is
 * bringing it back), `away` (its machine is not connected), `elsewhere` (another KT, such as a
 * terminal, has it open), or "" (stopped by the user, or a session too old to say).
 */
export function sessionStatus(session) {
  if (session?.open_in) return "elsewhere"
  const reason = session?.stop_reason
  if (reason === "crash") return "crashed"
  if (["shutdown", "coming", "away", "elsewhere"].includes(reason)) return reason
  if (!reason && session?.lifecycle?.live) return "running"
  return ""
}

/** The status of a listed session now: one that runs says so before the list is read again. */
export function statusNow({ status }, live) {
  return live && status ? "running" : status
}

/** The machine a session is on or last ran on, all of a team; "" for the computer of the server. */
export function machineOf(row) {
  if (row.parts?.length) {
    const nodes = row.parts.map((part) => part.node_id)
    return nodes.filter((one) => one && one !== HOST).join(", ")
  }
  const node = row.live?.node_id || row.node
  return node === HOST ? "" : node
}

/** Where a session is besides this computer, in words of `t`: "on X", or "also on X" for a team with a part here; "". */
export function machineText(row, t) {
  const node = machineOf(row)
  if (!node) return ""
  const here = row.parts?.some((part) => !part.node_id || part.node_id === HOST)
  return t(here ? "lab.rail.projects.alsoOnNode" : "lab.rail.projects.onNode", { node })
}

/** The machines a `historyRow` waits for or runs without, or "" when there is none or it does not say. */
export function awayOn({ status, node, parts }) {
  if (status !== "away" && status !== "running") return ""
  const away = parts.filter((part) => part.stop_reason === "away").map((part) => part.node_id)
  return away.join(", ") || (status === "away" ? node : "")
}

/**
 * Why a session, or parts of its team, did not come back after a restart:
 * `{error, againAt, path, who}` each. `who` names the creatures of a part and
 * their machine, "" for a session of one part.
 */
function notBackIn(session) {
  const whoIs = ({ agents, node_id: node }) =>
    [(agents || []).join(", "), node === HOST ? "" : node].filter(Boolean).join(" · ")
  const parts = session?.parts?.length > 1 ? session.parts : [session]
  return parts
    .map((part) => ({ part, why: notBackOf(part) }))
    .filter(({ why }) => why)
    .map(({ part, why }) => ({ ...why, who: part === session ? "" : whoIs(part) }))
}

/**
 * Display fields of one saved session. `label` is the session's name, else
 * its one-line summary, else what was said first in it, else the recipe/creature it
 * started from (`labelFrom` says which); `key` is the storage name, never shown. `chip` is the
 * recipe where neither the label nor the config says it. `line` is the summary when not already the label, else the
 * latest prompt, or what a Gem said last; `asked` is the first prompt of a session without a summary, unless the
 * label says it. All read as plain text, and `summaryText` is the summary as it
 * was written. Plus the config, the members and their count, working directory, the
 * project it belongs to (as the server says), its machine, status, origin,
 * the Gem that lives in it, the creature Studio raises in it (`studio`) or who started it for the user, turn count, the
 * latest exchange, whether the last turn `failed`, and the `damage` of its file:
 * `unreadable`, `repairable` (by resuming it), or "". With `t` a yes or no that was
 * pressed on a question is in the words of the page.
 */
export function historyRow(session, t = null) {
  const config = baseName(session?.config_path)
  const recipe = savedSessionLabel(session)
  const gemId = session?.kept_by?.kind === "gem" ? session.kept_by.id : ""
  const summaryText = writtenSummary(session)
  const present = session?.creatures?.length ? session.creatures : session?.agents || []
  const summary = plainLine(summaryText)
  const preview = extractTextPreview(session?.preview, 200)
  const first = firstSaid(session)
  const studio = session?.studio || null
  const [from, name] = calledBy(session)
  const labelFrom = from || "recipe"
  const label = name || session?.kt_name || recipe
  const typed = (session?.last_user || "").trim()
  const lastUser = t ? quotedAnswer(typed, t) : typed
  const lastReply = (session?.last_reply || "").trim()
  const latest = gemId ? lastReply : lastUser || preview
  const line = (labelFrom !== "summary" && summary) || plainLine(latest)
  const asked = gemId ? "" : first || plainLine(lastUser)
  return {
    key: session.name,
    label,
    labelFrom,
    recipe,
    line: repeats(line, label) ? "" : line,
    asked: summary || repeats(asked, label) ? "" : asked,
    summary,
    summaryText,
    summaryFrom: (summary && session?.summary_source) || "",
    // The files of one that Studio made have names of its own, which say nothing.
    config: studio ? "" : config,
    chip: !studio && recipe !== label && recipe !== config ? recipe : "",
    studio,
    failed: Boolean(session?.last_turn_failed),
    damage: session?.damage || "",
    agents: present.length,
    agentNames: present,
    pwd: session?.pwd || "",
    pwdName: studio ? "" : baseName(session?.pwd),
    projectId: session?.project?.id || "",
    projectName: projectLabel(session?.project),
    preview,
    lastUser,
    // Who wrote that, when it was not the reader.
    lastUserBy: session?.given?.asked || "",
    lastReply,
    turns: session?.turn_count || 0,
    node: originNode(session),
    // The sessions of a team, one for each of its machines.
    parts: session?.parts || [],
    status: sessionStatus(session),
    // What else has it open, in every language.
    openIn: session?.open_in || null,
    // It comes back once the KT before this one has closed it.
    formerEnds: Boolean(session?.former_ends),
    // the port of the KT it ran in, which alone brings it back
    ofPort: session?.of_port || null,
    notBack: notBackIn(session),
    gemId,
    // The machine whose own part this is, when the session went on on another one.
    keptFrom: session?.kept_from || "",
    startedBy: session?.started_by || "",
    // Who gave this copy, on a server with accounts.
    givenBy: session?.given?.by || "",
    forkedFrom: session?.parent_session_id || "",
    forks: session?.forked_children?.length || 0,
    migratedFrom: session?.migrated_from_version || 0,
    lastActive: session?.last_active || "",
    createdAt: session?.created_at || "",
    // It is brought into the present format when it is resumed.
    converts: Boolean(session?.converts),
    hasVectorIndex: !!session?.has_vector_index,
    // The part of the conversation with the words of a search, when nothing else here has them.
    said: session?.said?.text || "",
  }
}

/** One line that tells the session of `row` from others: its label, else what was asked in it. */
export function knownBy({ label, labelFrom, line }) {
  return (labelFrom === "recipe" && line) || label
}

/**
 * When a session was last active, for a row: the time today, "yesterday",
 * "N days ago" within a week, else the date, with its year when that is another one. `t` supplies the words.
 */
export function whenLabel(value, t, now = new Date()) {
  if (!value) return ""
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return ""
  const startOf = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime()
  const days = Math.round((startOf(now) - startOf(d)) / 86400000)
  if (days <= 0) return dateText(d, { hour: "2-digit", minute: "2-digit" })
  if (days === 1) return t("sessions.yesterday")
  if (days < 7) return t("sessions.daysAgo", { count: days })
  const year = d.getFullYear() === now.getFullYear() ? {} : { year: "numeric" }
  return dateText(d, { month: "short", day: "numeric", ...year })
}

/**
 * A page of rows under project headings, in the order each project first
 * appears: `[{ id, name, rows }]`, with "" as the id of rows in no project.
 */
export function groupByProject(rows) {
  const groups = new Map()
  for (const row of rows) {
    const id = row.projectId || ""
    if (!groups.has(id)) groups.set(id, { id, name: row.projectName || "", rows: [] })
    groups.get(id).rows.push(row)
  }
  return [...groups.values()]
}
