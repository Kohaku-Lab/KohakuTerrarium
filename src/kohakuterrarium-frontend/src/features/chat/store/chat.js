import { ElMessage } from "element-plus"
import { getCurrentInstance, markRaw, reactive, shallowReactive, toRaw, watch } from "vue"
import { folderMoved } from "@/features/chat/message/folderMoved"
import { snapshotContent } from "@/features/chat/message/contentSnapshot"
import { sameValue, updateRow } from "@/features/chat/store/history/sameRow"
import {
  extractReasoning,
  mergeReasoningSegments,
} from "@/features/chat/message/thoughts/chatReasoning"
import {
  endLeftOpen,
  noneRuns,
  readSummary,
  rowFor,
  runningRow,
  whyOf,
  writerOf,
} from "@/features/chat/message/compaction"
import { reduceModelRecovery } from "./sending/recovery"
import { inlineUiActions } from "./onScreen/inlineUi"
import { widgetStateActions } from "./onScreen/widgetStates"
import { chatNameActions } from "@/features/chat/who/names"
import { keepTabs, keptTabs } from "@/state/sessions/keptConversations"
import { isStillThere, nameSenders, releaseRoster, syncRoster } from "@/features/chat/who/roster"
import { workActions } from "./inbound/work"
import { awayActions } from "./sending/away"
import { guestWordsActions } from "@/features/chat/who/guestWords"
import { queueChangeActions } from "./sending/queueChanges"
import { secondTabActions } from "@/features/chat/who/secondTab"
import { shownTabActions } from "@/features/chat/who/shownTabs"
import { answerActions } from "./answers"
import { unansweredActions } from "./sending/unanswered"
import {
  ackLiveWidget,
  closeAllLiveWidgets,
  closeLiveWidget,
  openLiveWidget,
} from "./onScreen/liveWidgets"

import {
  injectScope,
  disposeScopeStore,
  registerScopeDisposer,
  scopeOfStoreId,
} from "@/platform/scope/useScope"
import {
  branchPathPairs,
  jobOf,
  pathMatcher,
  pathMatches,
  recordSameThing,
} from "./history/replayRecords"
import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"
import {
  adoptQuestions,
  attentionSummary,
  createAttentionState,
  markAttentionRead,
  publishAttention,
  reduceAttentionEdge,
  removeAttentionScope,
  restoreAttentionFromHistory,
} from "@/state/attention/attention"
import {
  adoptLocalCommandResultSelections,
  bindLocalCommandResultContexts,
  buildLocalCommandResultMessage,
  captureLocalCommandResultContext,
  inOrderGiven,
  isLocalAnswer,
  loggedAnswer,
  mergeLocalCommandResults,
  placeGiven,
  registerLocalCommandResultContext,
  releaseLocalCommandResultContext,
  runsAsCommand,
} from "@/features/chat/store/commandResults"
import { noteDelivery } from "@/features/chat/store/inbound/channelDelivery"
import { waitsByRow } from "@/features/chat/store/inbound/outputWaits"
import { channelRow } from "@/features/chat/store/inbound/channelRow"
import { roomFor } from "@/features/chat/store/history/held"
import { isUpToDate } from "@/features/chat/store/history/upToDate"
import { continuedRows, withCutAnswer, withOnTheirWay } from "@/features/chat/store/continuedRows"
import {
  channelMessageId,
  forgetUnsure,
  idFor,
  placeIn,
  sendUnder,
} from "@/features/chat/store/sending/sentAgain"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import {
  cardSurface,
  isPearlDeletion,
  isPearlReturn,
  pictureCards,
} from "@/features/chat/store/onScreen/pictureCards"
import { useClusterStore } from "@/state/machines/cluster"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useInstancesStore } from "@/state/sessions/instances"
import { useShellKind } from "@/platform/device/useShellKind"
import { useHostsStore } from "@/platform/hosts/hosts"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useNotificationsStore } from "@/state/attention/notifications"
import { useStatusStore } from "@/state/sessions/status"
import { agentAPI, sessionAPI, terrariumAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { costIn, madeMedia, sumCosts, sumUsage } from "@/platform/cost/cost"
import { createHistoryPageController } from "@/features/chat/store/history/pageController"
import { carriedEvents } from "@/features/chat/who/carry"
import { giveChatStores } from "@/features/chat/store/chatStores"
import { backgroundResultFields } from "@/features/chat/message/backgroundResult"
import {
  awayText,
  isSavingNote,
  questionIsShown,
} from "@/features/chat/message/refused/fileNote.js"
import { conflictCodeText, translate } from "@/platform/i18n/i18n"
import { extractTextPreview } from "@/state/message/multimodal"
import { withoutSymbolParts } from "@/features/chat/message/symbolParts"
import { isProjectMovePendingError, PROJECT_MOVE_HINT } from "@/state/sessions/projects/projectMove"
import {
  askAgain,
  openBeside,
  patchQuestion,
  withQuestionsBeside,
} from "@/features/chat/store/questions"
import { ensureBuiltinWidgetRenderers } from "@/features/chat/widgets/builtin"
import { answeredByTyping } from "@/features/questions/model"
import { dropTypedAnswer } from "@/features/questions/typedAnswers"
import { isOpenQuestion, legacyKindOf, widgetFromMessage } from "@/state/message/widgetModel"
import { helloRenderers, watchHelloRenderers } from "@/ext/kinds/chat/widgets"
import { asShown, isRestartNote, RESTARTED } from "@/features/chat/store/inbound/inboundMessage"
import { syncQueuedMessages } from "@/features/chat/store/inbound/waitingEvents"
import { extractTextContent, resultWithError } from "@/features/chat/tools/callResult"
import { nextToolDraft } from "@/features/chat/tools/toolDraft"
import { comeBack } from "@/platform/ws/comeBack"
import { doubtServer, serverSilent } from "@/platform/ws/serverSilent"
import { watchSocket } from "@/platform/ws/socketWatch"
import { openSocket } from "@/platform/ws/wsUrl"

const BRANCH_RESYNC_DELAY_MS = 350
// How often a history that was out of date before it came is asked for again.
const READS_AGAIN = 3
// So long an open connection waits for a history that was asked for before it.
const FIRST_READ_MS = 1000
const after = (ms) => new Promise((done) => setTimeout(done, ms))
const COME_BACK = { least: 500, most: 10000 }
// Why a connection is over while the server speaks on others.
const SERVER_ANSWERS = "server answers"
// Why the server ends a chat connection whose session got or lost a part on another machine.
const TEAM_CHANGED = "team changed"
// How often a held follow-up re-reads history to see whether its turn is still coming.
const HELD_FOLLOW_UP_CHECK_MS = 2000
const COMMAND_INVENTORY_TTL_MS = 30_000
// A pending branch op whose expected branch never lands (e.g. the edit
// request was lost before dispatch) must not keep the stale-history
// guard alive forever — after this many incomplete retries the guard is
// dropped and the view reconciles to whatever the backend has.
const BRANCH_RESYNC_MAX_RETRIES = 40

/** The row of a trigger that fired; its content may be text or a list of parts. */
function _triggerMessage(data, id, timestamp) {
  const channel = data.channel || ""
  const sender = data.sender || ""
  const why = Array.isArray(data.why) && data.why.length ? data.why : null
  const reason = why ? (data.detail || "").replace(/^\[gem\] /, "") : ""
  const label = channel ? `channel: ${channel}` : reason || data.trigger_id || data.name || ""
  return {
    id,
    role: "trigger",
    content: sender ? `${label} from ${sender}` : label,
    triggerContent: extractTextPreview(data.content, Infinity),
    triggerName: data.trigger_id || "",
    triggerUiName: data.ui_name || "",
    triggerKind: data.event_type || "",
    why,
    // When the wake of a Gems began that this turn is, as its diary has it.
    wake: data.wake ?? null,
    channel,
    sender,
    messageId: data.message_id || "",
    replyTo: data.reply_to || "",
    quote: data.quote || null,
    timestamp,
  }
}

/** The row of what a page of the canvas sent to the creature. */
function _pageMessage(data, id, timestamp) {
  return {
    id,
    role: "trigger",
    fromPage: true,
    content: data.page || "",
    triggerContent: data.content || "",
    timestamp,
  }
}

/** Transcript marker for a turn that a Drive delivery started, called by what the Drive is for. */
function _driveTurnMessage(data, id, timestamp) {
  const purpose = (data.objective || "").trim().slice(0, 240).split("\n")[0]
  return {
    id,
    role: "trigger",
    content: ["Drive", purpose || data.drive_id].filter(Boolean).join(": "),
    triggerContent: data.objective || "",
    channel: "",
    sender: "",
    driveId: data.drive_id || "",
    timestamp,
  }
}

/** Whether `data` tells of another model than `known`, and has no name for it: the known name is gone then. */
function _losesModelName(known, data) {
  return !!data.model && !data.llm_name && !!known?.model && known.model !== data.model
}

function _newRequestId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID()
  return `branch_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`
}

function normalizeContentParts(content) {
  if (!Array.isArray(content)) return null
  return content.filter(
    (part) =>
      part &&
      typeof part === "object" &&
      typeof part.type === "string" &&
      ["text", "image_url", "file"].includes(part.type),
  )
}

const ATTENTION_INTERACTIVE_TYPES = ["ask_text", "confirm", "selection", "card"]
const ATTENTION_SUMMARY_MAX = 200
// Accumulators re-normalize (whitespace + trim) once they pass this bound,
// then refuse further growth; summaries only ever read the first
// ATTENTION_SUMMARY_MAX characters, so the retained copy stays bounded no
// matter how long the turn streams.
const ATTENTION_ACCUMULATOR_CEILING = ATTENTION_SUMMARY_MAX * 2

/** A frame after which no tool call is still streaming its arguments. */
function endsToolArgsProgress(data) {
  if (["processing_end", "idle", "text", "processing_error"].includes(data.type)) return true
  return data.type === "activity" && ["tool_start", "subagent_start"].includes(data.activity_type)
}

function _truncateAttentionSummary(text) {
  const flat = String(text || "")
    .replace(/\s+/g, " ")
    .trim()
  if (!flat) return ""
  return flat.length > ATTENTION_SUMMARY_MAX ? `${flat.slice(0, ATTENTION_SUMMARY_MAX - 1)}…` : flat
}

/** Fold one streamed chunk into the per-tab accumulator, bounded.
 *
 * Normalizing at the ceiling keeps the retained copy tiny for arbitrarily
 * long responses while producing the same summary as normalizing the full
 * text: leading whitespace is dropped before the first ceiling compaction,
 * and a summary never reads past the first ATTENTION_SUMMARY_MAX chars.
 */
function _accumulateAttentionStreamText(accumulated, chunk) {
  const next = (accumulated || "") + chunk
  if (next.length > ATTENTION_ACCUMULATOR_CEILING) {
    const flat = next.replace(/\s+/g, " ").trim()
    return flat.length > ATTENTION_ACCUMULATOR_CEILING
      ? flat.slice(0, ATTENTION_ACCUMULATOR_CEILING)
      : flat
  }
  return next
}

/**
 * Extract a bounded notification summary from a live WS frame.
 *
 * Called from ``_onMessage`` BEFORE the frame's own handler stores anything.
 * Interactive prompts are read from the frame payload; completion summaries
 * come from the turn's raw stream text accumulated in
 * ``_attentionStreamTextByTab`` — which is collected before branch-view
 * gating, so the preview describes the response that just completed even
 * when the user is viewing a different branch, and a text-less turn
 * summaries to "" instead of surfacing a stale earlier turn.
 */
const SENT_INPUT_IDS_MAX = 128

function _attentionEdgeSummary(data, streamedText) {
  const legacyWidget = data.type === "widget" && legacyKindOf(data.payload?.renderer)
  if (ATTENTION_INTERACTIVE_TYPES.includes(data.type) || legacyWidget) {
    const payload = legacyWidget ? data.payload?.spec || {} : data.payload || {}
    if (payload.question_id)
      return _truncateAttentionSummary([payload.title, payload.text].filter(Boolean).join("\n"))
    return _truncateAttentionSummary(
      payload.prompt || payload.body || payload.text || payload.title,
    )
  }
  if (data.type === "processing_end") return _truncateAttentionSummary(streamedText)
  return ""
}

/** A chat message for a recorded ``widget`` row (legacy kinds map to ``ui_event``). */
function _widgetMessageFromRow(evt, tab) {
  const widgetId = evt.widget_id
  if (!widgetId) return null
  const kind = legacyKindOf(evt.renderer)
  if (kind) {
    return _legacyWidgetMessage(tab, widgetId, kind, evt.spec || {}, {
      interactive: !!evt.interactive,
      surface: evt.surface || "chat",
      timestamp: "",
    })
  }
  return _genericWidgetMessage(tab, widgetId, {
    renderer: evt.renderer,
    version: evt.version,
    title: evt.title,
    spec: evt.spec,
    state: evt.state,
    fallback: evt.fallback,
    routing: evt.routing,
    interactive: !!evt.interactive,
    surface: evt.surface,
    timestamp: "",
  })
}

function _legacyWidgetMessage(tab, eventId, kind, payload, { interactive, surface, timestamp }) {
  return {
    id: `ui_${eventId}`,
    role: "ui_event",
    uiEventType: kind,
    eventId,
    payload,
    interactive,
    surface: surface || "chat",
    tab,
    timestamp,
    replied: false,
    superseded: false,
    timedOut: false,
    cancelled: false,
    repliedActionId: "",
    repliedValues: null,
    viaWidget: true,
  }
}

function _genericWidgetMessage(tab, eventId, payload) {
  return {
    id: `w_${eventId}`,
    role: "widget",
    eventId,
    renderer: payload.renderer || "",
    version: payload.version || 1,
    title: payload.title || "",
    spec: payload.spec ?? null,
    state: { ...(payload.state || {}) },
    fallback: payload.fallback || "",
    routing: payload.routing || "agent",
    awaiting: payload.awaiting === true,
    interactive: payload.interactive === true,
    surface: payload.surface || "chat",
    tab,
    timestamp: payload.timestamp ?? new Date().toISOString(),
    closed: false,
    closeReason: "",
    lastAck: null,
  }
}

/** The call `jobId` in the last rows of a replay. */
function _callOf(rows, jobId) {
  for (let i = rows.length - 1; i >= 0; i--) {
    const call = rows[i].parts?.find((part) => part.type === "tool" && part.jobId === jobId)
    if (call) return call
  }
  return null
}

/** The chat card of one pearl version; its number comes from the pearl list. */
function _pearlMessage(evt) {
  return {
    id: `pearl_${evt.version_id}`,
    role: "pearl",
    pearlId: evt.pearl_id,
    versionId: evt.version_id,
    kind: evt.kind || "page",
    title: evt.title || "",
    surface: cardSurface(evt),
    change: evt.change || null,
    timestamp: evt.ts ? new Date(evt.ts * 1000).toISOString() : "",
  }
}

/** Apply a widget patch (``spec`` replace, ``state`` merge, ``title``, ``fallback``, ``awaiting``). */
function _applyWidgetPatch(message, patch) {
  if (!patch || typeof patch !== "object") return
  if (message.role === "ui_event") {
    if (patch.spec && typeof patch.spec === "object") message.payload = patch.spec
    patchQuestion(message, patch)
    return
  }
  if ("spec" in patch) message.spec = patch.spec
  if (patch.state && typeof patch.state === "object")
    message.state = { ...message.state, ...patch.state }
  if (typeof patch.title === "string") message.title = patch.title
  if (typeof patch.fallback === "string") message.fallback = patch.fallback
  if (typeof patch.awaiting === "boolean") message.awaiting = patch.awaiting
}

/** Remember an input id this store sent, keeping the newest ``SENT_INPUT_IDS_MAX``. */
function _rememberSentInput(store, id) {
  if (!store._sentInputIds) store._sentInputIds = markRaw(new Set())
  const ids = store._sentInputIds
  ids.add(id)
  if (ids.size > SENT_INPUT_IDS_MAX) ids.delete(ids.values().next().value)
}

/**
 * Close a widget message. Legacy kinds keep the answer given and whether it was
 * answered (from the session's record), answered elsewhere (seen live), timed out or
 * cancelled. A recorded ``superseded`` is a cancelled one: answers are recorded as such.
 */
function _closeWidgetMessage(message, close = {}, { recorded = false } = {}) {
  const reason = close.reason || ""
  // the message of the user that was taken for the answer
  if (close.input_id) message.saidAs = close.input_id
  if (message.role === "ui_event") {
    if (reason === "settled" || reason === "replaced") {
      message.ended = reason
      message.repliedValues = close.values || null
      message.superseded = true
      return
    }
    if (reason === "replied" && close.action_id) {
      _showAnswer(message, close, { recorded })
      return
    }
    const unanswered = reason === "timeout" || reason === "cancelled"
    if (message.replied && (recorded || !unanswered)) return
    if (unanswered) _takeBackAnswer(message)
    if (reason === "timeout") {
      message.timedOut = true
      return
    }
    if (reason === "cancelled" || (reason === "superseded" && recorded)) {
      message.cancelled = true
      return
    }
    if (reason === "replied" && recorded) message.replied = true
    else message.superseded = true
    return
  }
  message.closed = true
  message.closeReason = reason
  message.awaiting = false
}

/** Show the answer that counted, which may be another than the one given here. */
function _showAnswer(message, close, { recorded = false } = {}) {
  const text = (values) => JSON.stringify(values || {})
  const own =
    message.replied &&
    message.repliedActionId === close.action_id &&
    text(message.repliedValues) === text(close.values)
  message.repliedActionId = close.action_id
  message.repliedValues = close.values || null
  message.repliedBy = close.by || ""
  message.cancelled = false
  message.replied = recorded || own
  message.superseded = !message.replied
  message.answerCounted = own
}

/** What became of the answer given here: it counted, came second, or nobody waited for it. */
function _answerAcked(message, eventId, status) {
  if (status === "accepted") {
    message.replied = true
    message.superseded = false
    message.answerCounted = true
    dropTypedAnswer(eventId)
  } else if (message.answerCounted) {
    // One that counted was sent twice.
  } else if (status === "superseded") {
    if (message.replied) _takeBackAnswer(message)
    message.superseded = true
  } else if (status === "unknown") {
    _answeredTooLate(message)
  }
}

/** Nobody got the answer that ``message`` shows as given. */
function _takeBackAnswer(message) {
  message.replied = false
  message.repliedActionId = ""
  message.repliedValues = null
}

/** The server knows of nobody who waits for the answer to ``message``. */
function _answeredTooLate(message) {
  if (message.replied) _takeBackAnswer(message)
  if (isOpenQuestion(message)) message.cancelled = true
}

/** Replay one recorded widget row onto its message. */
function _applyWidgetRow(message, type, evt) {
  switch (type) {
    case "widget_update":
      _applyWidgetPatch(message, evt.patch)
      break
    case "widget_state":
      if (message.role === "ui_event") patchQuestion(message, evt)
      else if (evt.state && typeof evt.state === "object") {
        message.state = { ...evt.state }
      }
      break
    case "widget_message":
      if (message.role === "ui_event") {
        message.replied = true
        message.repliedActionId = evt.name || ""
        message.repliedValues = evt.data || null
      }
      break
    case "widget_close":
      _closeWidgetMessage(message, evt, { recorded: true })
      break
  }
}

function normalizeMessageContent(given) {
  const content = withoutSymbolParts(given)
  const rawContent = Array.isArray(content) ? snapshotContent(content) : content
  const contentParts = normalizeContentParts(rawContent)
  return {
    content: typeof content === "string" ? content : extractTextContent(content),
    contentParts,
    rawContent,
  }
}

/** A message of the user as a row; `at` is when it was typed, in milliseconds. */
function inputRow(content, eventId, at) {
  const normalized = normalizeMessageContent(content)
  return {
    id: "u_" + at,
    role: "user",
    content: normalized.content,
    contentParts: normalized.contentParts,
    rawContent: normalized.rawContent,
    eventId,
    timestamp: new Date(at).toISOString(),
  }
}

function _insertReasoningSegments(message, rawSegments, idPrefix = "reasoning_") {
  if (!message || !Array.isArray(rawSegments) || !rawSegments.length) return
  const segments = mergeReasoningSegments(rawSegments)
  const parts = Array.isArray(message.parts) ? message.parts : []
  const start = Number.isInteger(message._reasoningCursor) ? message._reasoningCursor : 0
  const out = []
  let cursor = Math.min(Math.max(start, 0), parts.length)
  let n = 0

  const nextText = (from) => parts.findIndex((part, idx) => idx >= from && part?.type === "text")
  const nextTool = (from, callId) =>
    parts.findIndex((part, idx) => idx >= from && part?.type === "tool" && part.jobId === callId)

  for (const segment of segments) {
    if (!segment || typeof segment !== "object") continue
    if (segment.type === "reasoning") {
      const part = {
        type: "reasoning",
        id: `${idPrefix}${n++}`,
        source: segment.source || "reasoning",
        text: segment.text || "",
      }
      if (segment.signature) part.signature = segment.signature
      out.push(part)
      continue
    }
    const anchor =
      segment.type === "text"
        ? nextText(cursor)
        : segment.type === "tool_call_ref"
          ? nextTool(cursor, segment.call_id)
          : -1
    if (anchor === -1) continue
    while (cursor < anchor) out.push(parts[cursor++])
    out.push(parts[cursor++])
  }
  while (cursor < parts.length) out.push(parts[cursor++])
  if (!out.length) return

  message.parts = [...parts.slice(0, start), ...out]
  message._reasoningCursor = message.parts.length
  const tail = message.parts[message.parts.length - 1]
  if (tail?.type === "text") {
    tail._roundEnd = true
    tail._streaming = false
  }
}

function contentSignature(content) {
  if (typeof content === "string") return JSON.stringify([{ type: "text", text: content }])
  return Array.isArray(content) ? JSON.stringify(content) : ""
}

// ── Per-tab message indexes (module-level by design) ──
// Live WS frames look up tool parts by job_id on every tool event;
// scanning every message×part per frame is O(N) and dominates long
// sessions. The indexes are pure caches over the message arrays,
// rebuilt on every wholesale replacement (``_setMessages``), so they
// stay out of Pinia state — reactive, devtools-visible copies would
// cost more than the scans they replace.
// Per-store paged-history controllers. One controller per (store, tab);
// a WeakMap keyed by the store instance keeps this out of reactive state
// and lets the per-scope disposer free it on tab/store teardown. The
// source it wraps already fences every async step by source-key /
// instance-generation / mutation-generation, so a response that returns
// after the user switched tab, session, or mutated history is discarded.
const _historyPageControllers = new WeakMap()

// Pinia's devtools plugin invokes every action with a fresh Proxy of the
// store as ``this``, so a receiver must never be used as a persistent
// key. ``toRaw`` resolves any wrapper to the one store instance.
function _storeKey(store) {
  return toRaw(store)
}

// By controller: the older page that is ready to be put in (`readyOlderHistory`).
const _aheads = new WeakMap()

/** What was made ready for just these records and this view of the branches, once; else null. */
function _takeAhead(controller, records, view) {
  const ahead = _aheads.get(controller)
  _aheads.delete(controller)
  return ahead?.records === records && sameValue(ahead.view, view || null) ? ahead : null
}

/** Whether a page of the history comes from a copy, which cannot tell what is being written. */
function _isCopy(payload) {
  return !payload.live && payload.is_processing !== false
}

/** Note on the records that no compaction in them still runs, where that is known. */
function _endRuns(controller, records, payload) {
  if (controller.kind === "saved" || payload.compacting === false) noneRuns(records || [])
}

function _historyPageMap(store) {
  const key = _storeKey(store)
  let map = _historyPageControllers.get(key)
  if (!map) {
    map = new Map()
    _historyPageControllers.set(key, map)
  }
  return map
}

const _indexesByStore = new WeakMap()

function _tabIndexes(store, tab) {
  const key = _storeKey(store)
  let byTab = _indexesByStore.get(key)
  if (!byTab) {
    byTab = new Map()
    _indexesByStore.set(key, byTab)
  }
  let idx = byTab.get(tab)
  if (!idx) {
    idx = { tools: new Map(), channelIds: new Set() }
    byTab.set(tab, idx)
  }
  return idx
}

function _indexMsgToolsInto(idx, msg) {
  const parts = toRaw(toRaw(msg)?.parts)
  if (!Array.isArray(parts)) return
  for (const part of parts) {
    const p = toRaw(part)
    if (p?.type === "tool" && p.jobId) idx.tools.set(p.jobId, reactive(p))
  }
}

/** What identifies ``part`` in both the shown and the stored form of a row, or null. */
function _partKey(part) {
  if (part?.type === "tool" && part.jobId) return `job:${part.jobId}`
  const id = part?.loggedId ?? part?.id
  return id != null ? `id:${id}` : null
}

/** Index in ``longer`` of the whole text that ``shown`` begins with the end of, or -1. */
function _wholeTextIndex(shown, longer) {
  const cut = shown[0]
  if (cut?.type !== "text" || cut._streaming || !cut.content) return -1
  const keys = longer.map(_partKey)
  // The text ends right before the next part both lists hold, or ends the longer list.
  const next = shown.slice(1).find((part) => _partKey(part) && keys.includes(_partKey(part)))
  const same = keys.indexOf(_partKey(cut))
  const at = same >= 0 ? same : (next ? keys.indexOf(_partKey(next)) : longer.length) - 1
  const whole = longer[at]
  return whole?.type === "text" && whole.content.endsWith(cut.content) ? at : -1
}

/** Complete a tool shown without its call, which an older page has now brought. */
function _extendTool(tool, fresh) {
  if (!Object.keys(tool.args || {}).length) {
    tool.args = fresh.args
    tool.argsCut = fresh.argsCut
  }
  tool.startedAt ??= fresh.startedAt
  if (tool.kind !== fresh.kind && fresh.kind === "subagent") tool.kind = fresh.kind
  if (!fresh.children?.length) return
  const shown = new Map((tool.children || []).map((child) => [_partKey(child), child]))
  const ids = new Set(fresh.children.map(_partKey))
  tool.children = [
    ...fresh.children.map((child) => shown.get(_partKey(child)) ?? child),
    ...(tool.children || []).filter((child) => !ids.has(_partKey(child))),
  ]
}

/** Give ``row`` the longer history ``fresh`` holds for it. Parts the row
 *  already shows stay as they are, since live frames may have updated them. */
function _extendRowUpward(row, fresh) {
  const shown = row.parts || []
  const longer = fresh.parts || []
  const byKey = new Map(shown.filter(_partKey).map((part) => [_partKey(part), part]))
  const wholeAt = _wholeTextIndex(shown, longer)
  // Without a common part the rows line up only when the shown one is all live output.
  if (wholeAt < 0 && byKey.size && !longer.some((part) => byKey.has(_partKey(part)))) return
  // Tools of a sub-agent whose call was not loaded stand alone until it is.
  const nested = new Set(longer.flatMap((part) => (part.children || []).map(_partKey)))
  const used = new Set()
  const parts = longer.map((part, index) => {
    const mine = index === wholeAt ? shown[0] : byKey.get(_partKey(part))
    if (!mine || used.has(mine)) return part
    used.add(mine)
    if (index === wholeAt) mine.content = part.content
    if (mine.type === "tool") _extendTool(mine, part)
    return mine
  })
  const rest = shown.filter(
    (part) => !used.has(part) && !(_partKey(part) && nested.has(_partKey(part))),
  )
  if (parts.length) row.parts = [...parts, ...rest]
  const keys = new Set([...(fresh._historyKeys || []), ...(row._historyKeys || [])])
  if (keys.size) row._historyKeys = [...keys]
}

/** A question that has ended in the log: no answer to it is on its way any more. */
function _endAnswer(row, fresh) {
  if (fresh.role !== "ui_event" || isOpenQuestion(fresh)) return
  if (row.answerOut || row.answerWaits || row.answerWaitsFor)
    Object.assign(reactive(row), { answerOut: false, answerWaits: false, answerWaitsFor: "" })
}

/** What was sent here among `rows` is on its way no more: a history that lacks it is right. */
function _arrived(rows) {
  for (const row of rows || []) if (row._onItsWay) delete row._onItsWay
}

/** The last row of the conversation itself; the answer to a command splits no reply. */
function _lastTurnRow(rows) {
  let at = rows.length - 1
  while (at >= 0 && rows[at].role === "command_result") at -= 1
  return rows[at]
}

/** Activities a history read replays into transcript rows. */
const LOGGED_ACTIVITIES = new Set([
  "tool_start",
  "tool_done",
  "tool_error",
  "subagent_start",
  "subagent_done",
  "subagent_error",
  "compact_start",
  "compact_complete",
  "compact_skipped",
  "background_result",
  "wire_inbound",
  "trigger_fired",
  "page_message",
  "drive_turn",
  "context_cleared",
  "interrupt",
  "processing_error",
  "assistant_reasoning",
  "token_usage",
])

/** Whether a history read brings back what the live ``frame`` puts in the transcript. */
function _isLoggedFrame(frame) {
  if (frame.type === "text" || frame.type === "image") return true
  const activity = frame.type === "activity" ? frame.activity_type || "" : ""
  return LOGGED_ACTIVITIES.has(activity) || activity.startsWith("subagent_tool_")
}

export function _parseSlashCommand(content) {
  let text = null
  if (typeof content === "string") {
    text = content
  } else if (
    Array.isArray(content) &&
    content.length === 1 &&
    content[0]?.type === "text" &&
    typeof content[0].text === "string"
  ) {
    text = content[0].text
  }

  if (!text?.startsWith("/")) return null
  const match = /^\/([^\s]+)(?:\s+([\s\S]*))?$/.exec(text)
  if (!match) return null
  return { command: match[1].toLowerCase(), args: match[2] || "" }
}

/** The open call in `sa` that `data` is about; older records name only its tool. */
function _openCallOf(sa, name, data, isOpen) {
  const call = data.call || ""
  return sa.children.find((c) => isOpen(c) && c.name === name && (c.call || "") === call)
}

/** What a sub-agent's call changed in a file, with the sub-agent's name. */
function _madeBy(data) {
  return data.change ? { change: { ...data.change, by: data.subagent || "" } } : {}
}

function toolResultPayload(result, data = {}) {
  // Backend flattens whitelisted metadata fields onto the top level
  // of the WS frame (see ``_STREAM_METADATA_KEYS`` in
  // studio/node/attach/event_stream.py) — including ``canvas_preview``.
  // History events do the same shape: canvas_preview lives at the
  // top level of the persisted ``tool_result`` event row. The FE's
  // ``resultMeta`` is the unified bag we expose to renderers, so
  // fold the flat keys back into a nested object here. Without this,
  // ``data.metadata`` is undefined and the canvas store never picks
  // the file preview up (Feat 1 wire-up bug).
  let resultMeta = data.result_meta || data.output_meta || data.metadata || null
  if (data.canvas_preview && (!resultMeta || !resultMeta.canvas_preview)) {
    resultMeta = { ...(resultMeta || {}), canvas_preview: data.canvas_preview }
  }
  if (data.change) resultMeta = { ...(resultMeta || {}), change: data.change }
  if (data.tool_metadata) {
    resultMeta = { ...(resultMeta || {}), ...data.tool_metadata }
  }
  const parts = normalizeContentParts(result)
  return {
    result,
    resultParts: parts ? markRaw(parts) : parts,
    resultMeta: resultMeta ? markRaw(resultMeta) : resultMeta,
    cut: !!data.output_cut && (data.result ? result !== data.result : true),
  }
}

function _restartRow(evt, id) {
  return {
    id,
    role: "trigger",
    content: "",
    triggerContent: normalizeMessageContent(evt.content).content || "",
    triggerName: RESTARTED,
    triggerUiName: "",
    channel: "",
    sender: "",
    timestamp: "",
  }
}

function _workspaceMoveMessage(notice, eventId, fallbackId) {
  const content = notice.replace(/^\[system\] /, "")
  return {
    id: typeof eventId === "number" ? `workspace_moved_${eventId}` : fallbackId,
    role: "system",
    content,
    moved: folderMoved(content),
    timestamp: "",
  }
}

/**
 * Convert OpenAI-format conversation history to frontend messages.
 */
export function _convertHistory(messages, options = {}) {
  const result = []
  const toolResults = {}
  // A paged snapshot keys each rendered row by its stable physical
  // identity so prepending another page does not shift every id. Legacy
  // full-read conversion keeps the positional ``h_<index>`` ids.
  const paged = !!options.paged
  const stableId = (msg) => {
    const key = msg?._history_key ?? msg?.message_id ?? msg?.id
    return key != null ? String(key) : null
  }
  const rowId = (msg) => (paged ? (stableId(msg) ?? `abs_${result.length}`) : `h_${result.length}`)
  for (const msg of messages) {
    if (msg.role === "tool") toolResults[msg.tool_call_id] = msg.content
  }
  for (const msg of messages) {
    if (msg.kind === "workspace_moved" && typeof msg.content === "string") {
      const id = rowId(msg)
      const message = _workspaceMoveMessage(msg.content, msg.event_id, id)
      if (paged) message._historyKeys = [id]
      result.push(message)
    } else if (msg.role === "user") {
      const normalized = normalizeMessageContent(msg.content)
      const id = rowId(msg)
      result.push({
        id,
        role: "user",
        content: normalized.content,
        contentParts: normalized.contentParts,
        rawContent: normalized.rawContent,
        timestamp: "",
        ...(paged ? { _historyKey: [id], _historyKeys: [id] } : {}),
      })
    } else if (msg.role === "assistant") {
      const tcs = (msg.tool_calls || []).map((tc) => ({
        id: tc.id,
        name: tc.function?.name || "unknown",
        kind: (tc.function?.name || "").startsWith("agent_") ? "subagent" : "tool",
        args: _parseArgs(tc.function?.arguments),
        status: "done",
        result: toolResults[tc.id] || "",
      }))
      const normalized = normalizeMessageContent(msg.content)
      const id = rowId(msg)
      const message = {
        id,
        role: "assistant",
        _fallbackReasoning: !Array.isArray(msg._kt_assistant_segments) ? extractReasoning(msg) : [],
        content: normalized.content,
        contentParts: normalized.contentParts,
        rawContent: normalized.rawContent,
        timestamp: "",
        tool_calls: tcs.length ? tcs : undefined,
        ...(paged ? { _historyKey: [id], _historyKeys: [id] } : {}),
      }
      if (Array.isArray(msg._kt_assistant_segments) && msg._kt_assistant_segments.length) {
        const tcById = new Map(tcs.map((tc) => [tc.id, tc]))
        const parts = []
        for (const segment of mergeReasoningSegments(msg._kt_assistant_segments)) {
          if (segment.type === "reasoning") {
            const part = {
              type: "reasoning",
              id: `h_${result.length}_r${parts.length}`,
              source: segment.source || "reasoning",
              text: segment.text || "",
            }
            if (segment.signature) part.signature = segment.signature
            parts.push(part)
          } else if (segment.type === "text" && segment.text) {
            parts.push({
              type: "text",
              id: `h_${result.length}_c${parts.length}`,
              content: segment.text,
            })
          } else if (segment.type === "tool_call_ref" && tcById.has(segment.call_id)) {
            const tc = tcById.get(segment.call_id)
            parts.push({
              type: "tool",
              id: `h_${result.length}_t${tc.id}`,
              jobId: tc.id,
              name: tc.name,
              kind: tc.kind,
              args: tc.args,
              status: tc.status,
              result: tc.result,
              tools_used: [],
              children: [],
            })
          }
        }
        for (const part of normalized.contentParts || []) {
          if (part.type === "image_url") {
            parts.push({
              type: "image_url",
              id: `h_${result.length}_img${parts.length}`,
              image_url: part.image_url,
              meta: part.meta,
            })
          }
        }
        message.parts = parts
        message._reasoningCursor = parts.length
      }
      result.push(message)
    }
  }
  return result
}

/**
 * Tells whether a record without event ids has changed. It holds the lengths of the texts,
 * not the texts: those are megabytes in a long session.
 */
function _physicalFingerprint(events) {
  return JSON.stringify(
    events
      .filter((evt) => !evt?._optimistic)
      .map((evt) => [
        evt?.type,
        evt?.turn_index,
        evt?.branch_id,
        typeof evt?.content === "string" ? evt.content.length : 0,
      ]),
  )
}

/**
 * Replay ordered event list to reconstruct chat view.
 *
 * Returns { messages, pendingJobs } where pendingJobs is a map of
 * jobId -> { name, type, startedAt } for tools/sub-agents that started
 * but never received a done/error event.
 */
/**
 * Build per-turn branch metadata from the event stream.
 *
 * Returns { byTurn: Map(turn_index -> { branches: number[], latestBranch: number,
 * eventIdsByBranch: Map(branch_id -> number[]) }), liveIds: Set<number>,
 * branchSelection: Map(turn_index -> selected_branch_id) }.
 *
 * branchSelection defaults to the latest branch per turn; callers can
 * override it (e.g. when the user clicks <1/N>) and re-run the replay.
 */
/**
 * Path-aware branch metadata.
 *
 * Each event optionally carries ``parent_branch_path`` — a list of
 * ``[turn_index, branch_id]`` pairs naming the live branch of every
 * prior turn at the moment the event was recorded. The frontend uses
 * this to correctly hide follow-up turns when the user switches an
 * earlier turn to a sibling branch whose subtree never produced them.
 *
 * Events without an explicit path (legacy / migrated streams) get one
 * derived from their position: snapshot of the highest branch_id seen
 * for every prior turn before this event in event order.
 */
function _indexParentPaths(events) {
  const paths = new Map()
  const latestByTurn = new Map()
  // The derived path of the turn being read, until a turn gains a branch.
  let derived = null
  for (const evt of events) {
    const ti = evt?.turn_index
    const bi = evt?.branch_id
    const eid = evt?.event_id
    const hasExplicitPath = Array.isArray(evt?.parent_branch_path)
    const explicit = branchPathPairs(evt?.parent_branch_path)
    if (typeof eid === "number") {
      if (hasExplicitPath) {
        paths.set(eid, explicit)
      } else if (typeof ti === "number") {
        if (derived?.turn !== ti) {
          const path = [...latestByTurn].filter(([t]) => t < ti).sort((a, b) => a[0] - b[0])
          derived = { turn: ti, path }
        }
        paths.set(eid, derived.path)
      }
    }
    if (typeof ti === "number" && typeof bi === "number") {
      const prev = latestByTurn.get(ti) || 0
      if (bi > prev) {
        latestByTurn.set(ti, bi)
        derived = null
      }
    }
  }
  return paths
}

// Answers derived from one cached event array, kept until it is replaced or changes length.
const _eventAnswers = new WeakMap()
const EVENT_ANSWER_LIMIT = 64

/** ``compute()`` for ``key``, computed once per cached event array. */
function _answerForEvents(events, key, compute) {
  if (!Array.isArray(events)) return compute()
  let cache = _eventAnswers.get(events)
  if (!cache || cache.length !== events.length) {
    cache = { length: events.length, answers: new Map() }
    _eventAnswers.set(events, cache)
  }
  if (cache.answers.has(key)) return cache.answers.get(key)
  const answer = compute()
  if (cache.answers.size >= EVENT_ANSWER_LIMIT) cache.answers.clear()
  cache.answers.set(key, answer)
  return answer
}

const _objectNumbers = new WeakMap()
let _lastObjectNumber = 0

/** A number that stands for this very object, for the key of an answer; 0 for none. */
function _numberOf(object) {
  const raw = toRaw(object)
  if (!raw) return 0
  if (!_objectNumbers.has(raw)) _objectNumbers.set(raw, ++_lastObjectNumber)
  return _objectNumbers.get(raw)
}

/**
 * Whether the viewed branches of earlier turns lead to ``branchId`` of ``turnIndex``.
 * Asked for every streamed frame; ``view`` and ``fallbackPath`` are replaced, never changed.
 */
function _branchMatchesViewedAncestors(events, view, turnIndex, branchId, fallbackPath) {
  const key = `ancestors:${turnIndex}:${branchId}:${_numberOf(view)}:${_numberOf(fallbackPath)}`
  return _answerForEvents(events, key, () =>
    _walkViewedAncestors(events, view, turnIndex, branchId, fallbackPath),
  )
}

/** The highest branch id recorded for ``turnIndex``, or 0. */
function _latestRecordedBranch(events, turnIndex) {
  return _answerForEvents(events, `latest:${turnIndex}`, () => {
    let latest = 0
    for (const evt of events) {
      if (evt?.turn_index === turnIndex && typeof evt?.branch_id === "number") {
        if (evt.branch_id > latest) latest = evt.branch_id
      }
    }
    return latest
  })
}

function _walkViewedAncestors(events, view, turnIndex, branchId, fallbackPath) {
  const parentPaths = _indexParentPaths(events || [])
  const selected = _resolveSelectedBranches(events || [], parentPaths, view)
  const anchor = events?.find(
    (event) => event?.turn_index === turnIndex && event?.branch_id === branchId,
  )
  const path = anchor
    ? Array.isArray(anchor.parent_branch_path)
      ? branchPathPairs(anchor.parent_branch_path)
      : parentPaths.get(anchor.event_id) || []
    : branchPathPairs(fallbackPath)
  for (const [turn, branch] of Object.entries(view || {})) {
    if (!selected.has(Number(turn))) selected.set(Number(turn), branch)
  }
  return pathMatches(path, selected, turnIndex)
}

function _resolveSelectedBranches(
  events,
  parentPaths,
  branchView,
  retainUnmatchedOverrides = true,
  liveBranch = null,
) {
  const branchesByTurn = new Map()
  for (const evt of events) {
    const ti = evt?.turn_index
    const bi = evt?.branch_id
    const eid = evt?.event_id
    if (typeof ti !== "number" || typeof bi !== "number") continue
    const path = typeof eid === "number" ? parentPaths.get(eid) || [] : []
    let bucket = branchesByTurn.get(ti)
    if (!bucket) {
      bucket = []
      branchesByTurn.set(ti, bucket)
    }
    if (!bucket.some((entry) => entry.branch === bi)) {
      bucket.push({ path, branch: bi })
    }
  }
  if (liveBranch) {
    const bucket = branchesByTurn.get(liveBranch.turnIndex) || []
    if (!bucket.some((entry) => entry.branch === liveBranch.branchId)) {
      bucket.push({
        path: branchPathPairs(liveBranch.parentBranchPath),
        branch: liveBranch.branchId,
      })
      branchesByTurn.set(liveBranch.turnIndex, bucket)
    }
  }
  const selected = new Map()
  const matches = pathMatcher(selected)
  const turns = [...branchesByTurn.keys()].sort((a, b) => a - b)
  for (const ti of turns) {
    const candidates = branchesByTurn.get(ti).filter((entry) => matches(entry.path, ti))
    if (branchView && Object.prototype.hasOwnProperty.call(branchView, ti)) {
      const requested = branchView[ti]
      const match = candidates.find((entry) => entry.branch === requested)
      if (match) {
        selected.set(ti, match.branch)
        continue
      }
      // Honor the override STRICTLY even when no candidate carries the
      // requested branch yet. Edit-regen / regenerate set ``branchView``
      // to a predicted branch BEFORE the backend's events arrive; the
      // previous ``Math.max(candidates)`` fallback flipped the render
      // back to the OLD branch during that gap, which the user
      // reported as "previous branch content suddenly displayed".
      // Returning ``requested`` keeps the predicted branch sticky;
      // ``liveIds`` then renders empty for that (turn, branch) until
      // the real events land. The next resync rebuilds correctly.
      if (retainUnmatchedOverrides) {
        selected.set(ti, requested)
        continue
      }
    }
    if (!candidates.length) continue
    selected.set(ti, Math.max(...candidates.map((entry) => entry.branch)))
  }
  return selected
}

/**
 * Whether the creature goes on with the versions of ``view``; ``served`` are those it goes on
 * with. A version in ``view`` that does not follow from the earlier ones chooses nothing.
 */
function _isServedView(events, view, served) {
  if (!served) return false
  const selected = _resolveSelectedBranches(events, _indexParentPaths(events), view, false)
  const recorded = new Set(events.map((event) => event?.turn_index))
  return Object.entries(view).every(([turn, branch]) => {
    const at = Number(turn)
    if (recorded.has(at) && selected.get(at) !== branch) return true
    return served[at] === undefined || served[at] === branch
  })
}

/** ``view`` with ``branch`` at ``turn``, and without the turns that followed on another one. */
function _viewUpTo(view, turn, branch) {
  const earlier = Object.entries(view || {}).filter(([at]) => Number(at) < turn)
  return { ...Object.fromEntries(earlier), [turn]: branch }
}

export function _normalizeBranchView(view) {
  if (!view || typeof view !== "object" || Array.isArray(view)) return {}
  const out = {}
  for (const [rawTurn, rawBranch] of Object.entries(view)) {
    const turn = Number(rawTurn)
    const branch = Number(rawBranch)
    if (Number.isInteger(turn) && turn > 0 && Number.isInteger(branch) && branch > 0) {
      out[turn] = branch
    }
  }
  return out
}

export function _collectBranchMetadata(events, branchView = null) {
  const parentPaths = _indexParentPaths(events)
  const branchSelection = _resolveSelectedBranches(events, parentPaths, branchView)
  const matchesSelection = pathMatcher(branchSelection)

  // Per-turn metadata, filtered to branches whose parent path is
  // consistent with the current selection of prior turns. The
  // navigator's <x/N> count reflects only siblings inside the live
  // subtree, not branches living under a different prior selection.
  const byTurn = new Map()
  for (const evt of events) {
    const ti = evt?.turn_index
    const bi = evt?.branch_id
    const eid = evt?.event_id
    if (typeof ti !== "number" || typeof bi !== "number") continue
    const path = typeof eid === "number" ? parentPaths.get(eid) || [] : []
    if (!matchesSelection(path, ti)) continue
    let bucket = byTurn.get(ti)
    if (!bucket) {
      bucket = { branches: [], latestBranch: 0, eventIdsByBranch: new Map() }
      byTurn.set(ti, bucket)
    }
    if (!bucket.eventIdsByBranch.has(bi)) {
      bucket.eventIdsByBranch.set(bi, [])
      bucket.branches.push(bi)
    }
    if (typeof eid === "number") bucket.eventIdsByBranch.get(bi).push(eid)
    if (bi > bucket.latestBranch) bucket.latestBranch = bi
  }
  for (const bucket of byTurn.values()) bucket.branches.sort((a, b) => a - b)

  const liveIds = new Set()
  for (const evt of events) {
    const eid = evt?.event_id
    const ti = evt?.turn_index
    const bi = evt?.branch_id
    if (typeof eid !== "number") continue
    if (typeof ti !== "number" || typeof bi !== "number") {
      liveIds.add(eid)
      continue
    }
    if (branchSelection.get(ti) !== bi) continue
    const path = parentPaths.get(eid) || []
    if (!matchesSelection(path, ti)) continue
    liveIds.add(eid)
  }
  return { byTurn, liveIds, branchSelection }
}

function _commandResultBranchSelection(events, branchView) {
  if (!Array.isArray(events)) return null
  return _collectBranchMetadata(events, branchView).branchSelection
}

function _dedupeAdjacentDuplicateEvents(events) {
  const out = []
  let previous = null
  const workspaceMoveIds = new Set()
  for (const evt of events || []) {
    if (evt?.type === "workspace_moved" && typeof evt.event_id === "number") {
      if (workspaceMoveIds.has(evt.event_id)) continue
      workspaceMoveIds.add(evt.event_id)
      out.push(evt)
      previous = null
      continue
    }
    const current = evt || {}
    if (previous && recordSameThing(previous, current)) continue
    out.push(evt)
    previous = current
  }
  return out
}

export function _prepareReplayEvents(events, branchView = null) {
  const dedupedEvents = _dedupeAdjacentDuplicateEvents(events)
  return {
    events: dedupedEvents,
    branchMetadata: _collectBranchMetadata(dedupedEvents, branchView),
  }
}

export function _replayEvents(messages, events, branchView = null, tab = "") {
  return _replayPreparedEvents(messages, _prepareReplayEvents(events, branchView), tab)
}

/** What an error row keeps of a turn that a plugin stopped. */
/** How a turn ended early: it was stopped, or its model's service answers again only later. */
function _stopFields(event) {
  const told = {
    ...(event.returns_at ? { returnsAt: event.returns_at } : {}),
    ...(event.refusal ? { refusal: event.refusal } : {}),
  }
  if (!event.stopped || told.returnsAt) return told
  return { stopped: true, ...(event.stop_parts ? { stopParts: event.stop_parts } : {}) }
}

function _errorOwnsResponse(rows, end, turnIndex, branchId) {
  if (typeof turnIndex !== "number") return false
  for (let i = end - 1; i >= 0; i--) {
    const row = rows[i]
    if (row.role === "user" && !row.injectedMidTurn) break
    if (row.turnIndex != null && row.turnIndex !== turnIndex) continue
    if (row.branchId != null && branchId != null && row.branchId !== branchId) continue
    if (row.isResponse || (row.role === "assistant" && row.parts?.length)) return false
  }
  return true
}

/** The events with ids in ``from..to`` that are on ``path``, or all of them without one. */
function _idsOfPath(events, path, from, to) {
  const on = path?.length ? new Map(branchPathPairs(path)) : null
  return events
    .filter((evt) => evt?.event_id >= from && evt.event_id <= to)
    .filter((evt) => !on || on.get(evt.turn_index) === evt.branch_id)
    .map((evt) => evt.event_id)
}

const _isAwayNote = (row) => row?.role === "file_note" && row.note?.kind === "away"

/** Move the lines about what a machine did alone to the turn where the two parted. */
function _placeAwayNotes(rows, branchSelection) {
  for (const row of rows.filter(_isAwayNote)) {
    row.currentBranch = branchSelection.get(row.note.turn)
    rows.splice(rows.indexOf(row), 1)
    const at = rows.findIndex((one) => one.turnIndex >= row.note.turn)
    rows.splice(at < 0 ? rows.length : at, 0, row)
  }
}

function _replayPreparedEvents(messages, prepared, tab = "") {
  // A terminal event is authoritative: liveness comes from the backend,
  // which withholds a job's terminal (``normalize_resumable_events`` with
  // ``live_job_ids``) for as long as it sees the job running. A job with
  // no terminal falls through to the pendingJobs sweep as "running"; a
  // terminal that reaches here (real OR ``_synthetic_resume``) belongs to
  // a job that is genuinely dead and renders "interrupted"/"error"/"done"
  // — dead work resumed from a saved session reads as interrupted, never
  // stuck "running" forever (UXI-04).
  if (!prepared?.events?.length) {
    return {
      messages: _convertHistory(messages),
      pendingJobs: {},
      events: prepared?.events || [],
      branchMetadata: prepared?.branchMetadata || null,
    }
  }

  const events = inOrderGiven(prepared.events)
  const { byTurn, liveIds, branchSelection } = prepared.branchMetadata

  // Pre-pass: a shown compact_replace hides the events of its own branch whose
  // event_id falls inside the replaced range. Mirrors Python replay_conversation
  // so resume + live show the same compact-summary bubble.
  const replacedIds = new Set()
  for (const evt of events) {
    if (evt?.type === "compact_replace" && liveIds.has(evt.event_id)) {
      const frm = evt.replaced_from_event_id
      const to = evt.replaced_to_event_id
      if (typeof frm === "number" && typeof to === "number") {
        for (const id of _idsOfPath(events, evt.compact_path, frm, to)) replacedIds.add(id)
      }
    }
  }

  const result = []
  let cur = null
  let _n = 0
  // Dedupe user-role renders across user_input + user_message duplicates
  // for the same (turn, branch).
  const _seenUserRender = new Map()
  // Track job lifecycle: started jobs and completed jobs
  const startedJobs = {} // jobId -> tool part reference
  const completedJobs = new Set() // jobIds that received done/error
  const pendingJobs = {}
  const interactiveMessages = new Map()
  const widgetMessages = new Map()
  // Closes that stand before the row of a widget: a new branch repeats that row.
  const earlyCloses = new Map()
  const pictures = pictureCards()

  // Positional ids ("h_" + result.length) shift whenever an earlier
  // event is hidden (compact_replace ranges, branch filtering), which
  // remounts every later message on each resync. Events carry stable
  // numeric ids — derive message/part ids from the originating event so
  // rebuilds reuse component instances. Falls back to the positional
  // form for synthetic events without an event_id.
  let curEventKey = null
  // Turn and branch of the event being replayed; an assistant row belongs to
  // those of the event that opens it. Explicitly undefined outside any turn,
  // because paged replay merges into stable rows.
  let curEventTurn = { turnIndex: undefined, branchId: undefined }
  // Untagged output after a user turn shows after that turn's selected branch.
  let lastUserTurn = 0
  const untaggedTurn = new WeakMap()

  function markUntagged(row) {
    if (curEventTurn.turnIndex === undefined && lastUserTurn) untaggedTurn.set(row, lastUserTurn)
  }

  function stableId(prefix) {
    return prefix + (curEventKey ?? String(result.length))
  }

  // Record the physical ``_history_key`` of an event that contributed to a
  // rendered row so a surviving row can be found by key after page-bounded
  // materialization merges or re-keys it (page-boundary text merge, cross-
  // page duplicate collapse). The fallback is the row's stable ``id``; the
  // viewport anchor resolves by key containment first.
  /** Note that `evt` belongs to the row `target`; the first one gives the row its time. */
  function addHistoryKey(target, evt) {
    if (target.timestamp === "" && Number.isFinite(evt?.ts)) {
      target.timestamp = new Date(evt.ts * 1000).toISOString()
    }
    const k = evt?._history_key != null ? String(evt._history_key) : null
    if (k == null) return
    if (!target._historyKeys) target._historyKeys = []
    if (!target._historyKeys.includes(k)) target._historyKeys.push(k)
  }

  // A rendered row owns the parts it holds. Tool and sub-agent updates
  // arrive on later events and must key the owning row, which is not
  // always ``cur`` (the row may already be closed).
  const _rowOfPart = new WeakMap()

  function pushKeyed(row, evt) {
    addHistoryKey(row, evt)
    result.push(row)
    return row
  }

  function keyOwningRow(part, evt) {
    const owner = (part && _rowOfPart.get(part)) || cur
    if (owner) addHistoryKey(owner, evt)
    return owner
  }

  function ensureCur() {
    if (!cur) {
      cur = {
        id: stableId("h_"),
        role: "assistant",
        parts: [],
        timestamp: "",
        _historyKeys: [],
        ...curEventTurn,
      }
      result.push(cur)
      _rowOfPart.set(cur, cur)
      markUntagged(cur)
    }
    return cur
  }

  function commitPendingReasoningRound(c) {
    if (!Number.isInteger(c._pendingReasoningCursor)) return
    c._reasoningCursor = c._pendingReasoningCursor
    c._pendingReasoningCursor = undefined
    const tail = c.parts.length ? c.parts[c.parts.length - 1] : null
    if (tail?.type === "text") {
      tail._roundEnd = true
      tail._streaming = false
    }
  }

  function appendText(content) {
    const c = ensureCur()
    commitPendingReasoningRound(c)
    const tail = c.parts.length ? c.parts[c.parts.length - 1] : null
    if (tail && tail.type === "text" && !tail._roundEnd) {
      tail.content += content
    } else {
      c.parts.push({ type: "text", content, id: stableId("txt_") })
    }
  }

  function _evtStartedTs(evt) {
    return typeof evt?.ts === "number" ? Math.round(evt.ts * 1000) : null
  }

  function addTool(name, kind, args, jobId, startedTs, argsCut = false) {
    const c = ensureCur()
    commitPendingReasoningRound(c)
    const tail = c.parts.length ? c.parts[c.parts.length - 1] : null
    if (tail && tail.type === "text") tail._streaming = false
    // Sub-agents run asynchronously in the background — the assistant
    // turn that spawned them can complete before they produce a result.
    // Default their status to "running" so a rebuild that walks the
    // event stream before ``subagent_result`` arrives doesn't fall
    // through to the "interrupted" sweep below.  Synchronous tools
    // still default to "done" because their result event almost always
    // immediately follows the call in the stream.
    const initialStatus = kind === "subagent" ? "running" : "done"
    const tool = {
      type: "tool",
      id: curEventKey ? "tool_" + curEventKey : `tool_${_n++}`,
      jobId: jobId || "",
      name,
      kind,
      args: markRaw(args || {}),
      argsCut,
      status: initialStatus,
      result: "",
      tools_used: [],
      children: [],
    }
    // Real start time from the persisted event — a rebuild mid-run
    // must not reset the visible elapsed timer to 0.
    if (startedTs) tool.startedAt = startedTs
    c.parts.push(tool)
    _rowOfPart.set(tool, c)
    if (jobId) startedJobs[jobId] = tool
    return tool
  }

  // Search ALL messages for a sub-agent part.
  // Same matching strategy as live _findSubagentPart.
  function findSubagent(saName, jobId) {
    // Pass 1: match by job_id (most reliable)
    if (jobId) {
      for (let i = result.length - 1; i >= 0; i--) {
        const msg = result[i]
        if (!msg.parts) continue
        for (let j = msg.parts.length - 1; j >= 0; j--) {
          const p = msg.parts[j]
          if (p.type === "tool" && p.kind === "subagent" && p.jobId === jobId) return p
        }
      }
    }
    // Pass 2: match by name (exact, startsWith, or includes)
    if (saName) {
      for (let i = result.length - 1; i >= 0; i--) {
        const msg = result[i]
        if (!msg.parts) continue
        for (let j = msg.parts.length - 1; j >= 0; j--) {
          const p = msg.parts[j]
          if (p.type !== "tool" || p.kind !== "subagent") continue
          if (p.name === saName || p.name.includes(saName) || saName.includes(p.name)) return p
        }
      }
    }
    // Pass 3: any sub-agent (last resort)
    for (let i = result.length - 1; i >= 0; i--) {
      const msg = result[i]
      if (!msg.parts) continue
      for (let j = msg.parts.length - 1; j >= 0; j--) {
        const p = msg.parts[j]
        if (p.type === "tool" && p.kind === "subagent") return p
      }
    }
    return null
  }

  const _ended = new WeakSet()

  /** A call inside a sub-agent started or ended. */
  function subagentToolStep(step, name, evt) {
    const detail = evt.detail || ""
    if (step === "tool_start") {
      keyOwningRow(addSubagentTool(name, { info: detail }, evt), evt)
    } else if (step === "tool_done" || step === "tool_error") {
      const failed = step === "tool_error" && { error: true, writtenBy: evt.written_by }
      const opts = { ..._madeBy(evt), ...failed }
      keyOwningRow(updateSubagentTool(name, detail, opts, evt), evt)
    }
  }

  function addSubagentTool(name, args, evt) {
    const sa = findSubagent(evt.subagent || "", evt.job_id || "")
    if (sa) {
      const tool = {
        type: "tool",
        id: curEventKey ? "tool_" + curEventKey : `tool_${_n++}`,
        name,
        kind: "tool",
        args: markRaw(args || {}),
        status: "done",
        result: "",
        tools_used: [],
        call: evt.call || "",
        toolCallId: evt.tool_call_id || "",
      }
      if (!sa.children) sa.children = []
      sa.children.push(tool)
      _rowOfPart.set(tool, _rowOfPart.get(sa) || cur)
      return tool
    }
    return addTool(name, "tool", args)
  }

  function updateSubagentTool(name, result, opts, evt) {
    const sa = findSubagent(evt.subagent || "", evt.job_id || "")
    if (sa?.children?.length) {
      const tc = _openCallOf(sa, name, evt, (p) => !_ended.has(p))
      if (tc) {
        _ended.add(tc)
        const payload = toolResultPayload(result || "", opts || {})
        tc.result = payload.result
        tc.resultParts = payload.resultParts
        tc.resultMeta = payload.resultMeta
        if (opts?.error) tc.status = "error"
        if (opts?.writtenBy) tc.writtenBy = opts.writtenBy
        return tc
      }
    }
    // One of the creature's own calls may have the same tool.
    return sa ? null : updateTool(name, result, opts)
  }

  function findToolByJobId(jobId) {
    for (let i = result.length - 1; i >= 0; i--) {
      const msg = result[i]
      if (!msg.parts) continue
      const tc = [...msg.parts].reverse().find((p) => p.type === "tool" && p.jobId === jobId)
      if (tc) return tc
    }
    return null
  }

  function updateTool(name, result, opts, jobId) {
    let tc = null
    if (jobId) {
      tc = findToolByJobId(jobId)
    }
    if (!tc && cur) {
      tc = [...cur.parts]
        .reverse()
        .find((p) => p.type === "tool" && p.name === name && (!jobId || !p.jobId))
    }
    if (!tc) {
      // Search all messages as final fallback (name match, or partial match for sub-agents)
      for (let i = result.length - 1; i >= 0 && !tc; i--) {
        const msg = result[i]
        if (!msg.parts) continue
        tc = [...msg.parts]
          .reverse()
          .find(
            (p) =>
              p.type === "tool" &&
              (!jobId || !p.jobId) &&
              (p.name === name || p.name.startsWith(name) || name.startsWith(p.name)) &&
              !p.result,
          )
      }
    }
    if (tc) {
      const payload = toolResultPayload(result || "", opts || {})
      tc.result = payload.result
      tc.resultParts = payload.resultParts
      tc.resultMeta = payload.resultMeta
      tc.cut = payload.cut
      const isInterrupted = opts?.interrupted || opts?.finalState === "interrupted"
      if (opts?.finalState === "cancelled") tc.stopped = true
      if (opts?.finalState === "not_started") tc.notStarted = true
      if (opts?.writtenBy) tc.writtenBy = opts.writtenBy
      if (isInterrupted) {
        tc.status = "interrupted"
      } else if (opts?.error) {
        tc.status = "error"
      } else {
        // Successful completion — sub-agents default to "running" in
        // ``addTool`` so a stream walked before ``subagent_result`` isn't
        // wrongly "done"; the terminal flips them to "done" here.
        tc.status = "done"
      }
      if (opts?.tools_used) tc.tools_used = opts.tools_used
      if (opts?.turns != null) tc.turns = opts.turns
      if (opts?.duration != null) tc.duration = opts.duration
      if (opts?.total_tokens != null) tc.total_tokens = opts.total_tokens
      if (opts?.prompt_tokens != null) tc.prompt_tokens = opts.prompt_tokens
      if (opts?.completion_tokens != null) tc.completion_tokens = opts.completion_tokens
      if (opts?.cached_tokens != null) tc.cached_tokens = opts.cached_tokens
      if (tc.jobId) completedJobs.add(tc.jobId)
      if (jobId) completedJobs.add(jobId)
    }
    return tc
  }

  function upsertCompactMessage(evt, status) {
    const round = evt.compact_round || evt.round || 0
    const fields = {
      round,
      ...(status === "done" ? { ...readSummary(evt), ...writerOf(evt) } : { summary: "" }),
      ...whyOf(evt),
      status,
      over: evt.over,
      messagesCompacted: evt.messages_compacted || 0,
    }
    const existing = rowFor(result, round, status)
    if (existing) return Object.assign(existing, fields)
    const compact = { id: stableId("compact_"), role: "compact", ...fields, timestamp: "" }
    result.push(compact)
    return compact
  }

  for (const logged of events) {
    const evt = asShown(logged)
    const t = evt.type
    const jobId = jobOf(evt)
    if (jobId && (t === "tool_call" || t === "subagent_call")) {
      pendingJobs[jobId] = {
        name: evt.name || (t === "subagent_call" ? "subagent" : "tool"),
        type: t === "subagent_call" ? "subagent" : "tool",
        startedAt: _evtStartedTs(evt),
        promotable: !evt.background,
      }
    }
    if (t === "activity:task_promoted" && pendingJobs[evt.job_id])
      pendingJobs[evt.job_id].promotable = false
    if (jobId && (t === "tool_result" || t === "subagent_result")) {
      completedJobs.add(jobId)
    }
    curEventKey = evt._history_key ?? (typeof evt.event_id === "number" ? `e${evt.event_id}` : null)
    curEventTurn = {
      turnIndex: evt.turn_index > 0 ? evt.turn_index : undefined,
      branchId: evt.branch_id > 0 ? evt.branch_id : undefined,
    }
    if ((t === "user_input" || t === "user_message") && evt.turn_index > 0) {
      lastUserTurn = evt.turn_index
    }

    // Skip events on a non-selected branch of their turn (siblings of
    // regen / edit+rerun stay on disk for the <1/N> navigator but
    // don't render in the default view).
    if (typeof evt.event_id === "number" && !liveIds.has(evt.event_id)) {
      continue
    }

    // Skip events covered by a compact_replace range (the summary
    // bubble emitted below replaces them).
    if (
      typeof evt.event_id === "number" &&
      replacedIds.has(evt.event_id) &&
      t !== "compact_replace"
    ) {
      continue
    }

    // ── Common types (both formats) ──
    if (t === "workspace_moved" && typeof evt.notice === "string") {
      cur = null
      pushKeyed(_workspaceMoveMessage(evt.notice, evt.event_id, stableId("h_")), evt)
    } else if (t === "user_input" || t === "user_message") {
      // Live-agent flows emit BOTH user_input + user_message for every
      // user turn (the first carries the trigger, the second is the
      // state-bearing replay event). The migration-from-snapshot path
      // emits ONLY user_message. Render the first one we see for each
      // (turn, branch) pair; skip the second.
      const ti = evt?.turn_index
      const bi = evt?.branch_id
      const key = typeof ti === "number" && typeof bi === "number" ? `${ti}/${bi}` : null
      if (key && _seenUserRender.has(key)) {
        const prior = _seenUserRender.get(key)
        addHistoryKey(prior, evt)
        if (prior && typeof evt.pending_id === "string") {
          prior.eventId = evt.pending_id
        }
        if (t === "user_message" && prior && typeof evt.event_id === "number") {
          prior.locator = { eventId: evt.event_id, turnIndex: ti, branchId: bi }
        }
        continue
      }
      cur = null
      if (isRestartNote(evt)) {
        const note = _restartRow(evt, stableId("h_"))
        pushKeyed(note, evt)
        if (key) _seenUserRender.set(key, note)
        continue
      }
      const normalized = normalizeMessageContent(evt.content)
      const userMessage = {
        id: stableId("h_"),
        role: "user",
        content: normalized.content,
        contentParts: normalized.contentParts,
        rawContent: normalized.rawContent,
        eventId: evt.pending_id || evt.request_id || undefined,
        writtenBy: evt.written_by || "",
        way: evt.way,
        timestamp: "",
        locator:
          t === "user_message" && typeof evt.event_id === "number"
            ? { eventId: evt.event_id, turnIndex: ti, branchId: bi }
            : null,
      }
      addHistoryKey(userMessage, evt)
      result.push(userMessage)
      if (key) _seenUserRender.set(key, userMessage)
    } else if (t === "user_input_injected") {
      // Mid-turn injection (Feat 3) — the user typed during processing
      // and the backend folded it into the running turn. Distinct
      // event type because it shares (turn, branch) with the trigger
      // that started the turn and would collide with the dedupe above.
      //
      // Order invariant: this bubble lands AFTER the assistant that
      // was streaming when it arrived, and the next text_chunk starts
      // a FRESH assistant after it. Without resetting ``cur``, every
      // subsequent text part would keep folding into the round-1
      // assistant — yielding [user(A), user(B), assistant("to-A to-B")]
      // instead of [user(A), assistant("to-A"), user(B), assistant("to-B")].
      if (cur) {
        for (const p of cur.parts) {
          if (p.type === "text") p._streaming = false
        }
      }
      cur = null
      const normalized = normalizeMessageContent(evt.content)
      const injected = {
        id: stableId("h_"),
        role: "user",
        content: normalized.content,
        contentParts: normalized.contentParts,
        rawContent: normalized.rawContent,
        eventId: evt.pending_id || evt.request_id || undefined,
        turnIndex: typeof evt?.turn_index === "number" ? evt.turn_index : null,
        injectedMidTurn: true,
        writtenBy: evt.written_by || "",
        timestamp: "",
      }
      addHistoryKey(injected, evt)
      result.push(injected)
    } else if (["ask_text", "confirm", "selection", "card"].includes(t)) {
      const uiEventId = evt.ui_event_id ?? evt.payload?.event_id
      if (!uiEventId || widgetMessages.has(uiEventId) || interactiveMessages.has(uiEventId))
        continue
      cur = null
      const message = {
        id: `ui_${uiEventId}`,
        role: "ui_event",
        uiEventType: t,
        eventId: uiEventId,
        payload: evt.payload || {},
        interactive: !!evt.interactive,
        surface: evt.surface || "chat",
        tab,
        timestamp: "",
        replied: false,
        superseded: false,
        timedOut: false,
        cancelled: false,
        repliedActionId: "",
        repliedValues: null,
      }
      addHistoryKey(message, evt)
      result.push(message)
      interactiveMessages.set(uiEventId, message)
    } else if (t === "ui_supersede" || t === "timeout") {
      const uiEventId = evt.ui_event_id ?? evt.payload?.event_id
      const target = interactiveMessages.get(uiEventId)
      if (target && !target.replied) target[t === "timeout" ? "timedOut" : "superseded"] = true
    } else if (t === "ui_reply_ack") {
      const uiEventId = evt.ui_event_id ?? evt.payload?.event_id
      const target = interactiveMessages.get(uiEventId)
      if (target && evt.status === "accepted") {
        target.replied = true
        target.superseded = false
      } else if (target && evt.status === "superseded" && !target.replied) {
        target.superseded = true
      }
    } else if (t === "widget") {
      const message = _widgetMessageFromRow(evt, tab)
      if (!message) continue
      if (widgetMessages.has(message.eventId)) {
        askAgain(widgetMessages.get(message.eventId), evt.spec)
        continue
      }
      const twin = interactiveMessages.get(message.eventId)
      if (twin) {
        twin.viaWidget = true
        widgetMessages.set(message.eventId, twin)
        continue
      }
      cur = null
      addHistoryKey(message, evt)
      result.push(message)
      widgetMessages.set(message.eventId, message)
      const close = earlyCloses.get(message.eventId)
      if (close) _applyWidgetRow(message, "widget_close", close)
    } else if (
      t === "widget_update" ||
      t === "widget_state" ||
      t === "widget_message" ||
      t === "widget_close"
    ) {
      const target = widgetMessages.get(evt.widget_id) || interactiveMessages.get(evt.widget_id)
      if (target) _applyWidgetRow(target, t, evt)
      else if (t === "widget_close") earlyCloses.set(evt.widget_id, evt)
    } else if (t === "pearl_version") {
      const page = isPearlReturn(evt) && widgetMessages.get(evt.pearl_id)
      if (page) page.closed = false
      if (!evt.version_id || isPearlDeletion(evt) || isPearlReturn(evt)) continue
      const message = _pearlMessage(evt)
      pictures.add(evt)
      cur = null
      addHistoryKey(message, evt)
      result.push(message)
    } else if (t === "processing_start") {
      cur = {
        id: stableId("h_"),
        role: "assistant",
        parts: [],
        timestamp: "",
        _historyKeys: [],
        ...curEventTurn,
      }
      result.push(cur)
      _rowOfPart.set(cur, cur)
      markUntagged(cur)
      addHistoryKey(cur, evt)
    } else if (t === "text" || t === "text_chunk") {
      // text_chunk is the Wave C per-chunk streaming format; replay
      // collapses consecutive chunks into one assistant text part.
      appendText(evt.content || "")
      if (cur) addHistoryKey(cur, evt)
    } else if (t === "processing_end" || t === "idle") {
      // Do NOT clear cur if sub-agents might still be adding tools to this message
      // But mark text as done
      if (cur) {
        for (const p of cur.parts) {
          if (p.type === "text") p._streaming = false
        }
      }
      cur = null

      // ── StreamOutput format (live WS): type="activity" wrapper ──
    } else if (t === "activity") {
      const at = evt.activity_type
      if (at === "trigger_fired") {
        cur = null
        pushKeyed(_triggerMessage(evt, stableId("h_"), ""), evt)
      } else if (at === "drive_turn") {
        cur = null
        pushKeyed(_driveTurnMessage(evt, stableId("drv_"), ""), evt)
      } else if (at === "token_usage") {
        if (cur) cur._pendingReasoningCursor = cur.parts.length
      } else if (at === "processing_complete") {
        // skip
      } else if (at === "context_cleared") {
        cur = null
        pushKeyed(
          {
            id: stableId("clear_"),
            role: "clear",
            messagesCleared: evt.messages_cleared || 0,
            timestamp: "",
          },
          evt,
        )
      } else if (at === "processing_error") {
        cur = null
        pushKeyed(
          {
            id: stableId("err_"),
            role: "error",
            errorType: evt.error_type || "Error",
            ..._stopFields(evt),
            content: evt.error || evt.detail || "Unknown error",
            timestamp: "",
            ...(typeof evt.turn_index === "number" ? { turnIndex: evt.turn_index } : {}),
            ...(typeof evt.branch_id === "number" ? { branchId: evt.branch_id } : {}),
          },
          evt,
        )
      } else if (at === "subagent_start") {
        const tool = addTool(
          evt.name,
          "subagent",
          evt.args || { info: evt.detail },
          evt.job_id,
          _evtStartedTs(evt),
        )
        tool.llm_name = evt.llm_name || ""
        tool.model = evt.model || ""
        keyOwningRow(tool, evt)
      } else if (at === "subagent_done") {
        const tool =
          findSubagent(evt.name, evt.job_id) ||
          addTool(evt.name, "subagent", {}, evt.job_id, _evtStartedTs(evt))
        tool.llm_name = evt.llm_name || tool.llm_name || ""
        tool.model = evt.model || tool.model || ""
        keyOwningRow(
          updateTool(
            evt.name,
            evt.result || evt.detail,
            {
              tools_used: evt.tools_used,
              turns: evt.turns,
              duration: evt.duration,
              total_tokens: evt.total_tokens,
              prompt_tokens: evt.prompt_tokens,
              completion_tokens: evt.completion_tokens,
              cached_tokens: evt.cached_tokens,
            },
            evt.job_id,
          ) || tool,
          evt,
        )
      } else if (at === "subagent_error") {
        const tool =
          findSubagent(evt.name, evt.job_id) ||
          addTool(evt.name, "subagent", {}, evt.job_id, _evtStartedTs(evt))
        tool.llm_name = evt.llm_name || tool.llm_name || ""
        tool.model = evt.model || tool.model || ""
        keyOwningRow(
          updateTool(
            evt.name,
            resultWithError(evt.result, evt) || evt.detail,
            {
              error: true,
              interrupted: !!evt.interrupted,
              finalState: evt.final_state,
              tools_used: evt.tools_used,
              turns: evt.turns,
              duration: evt.duration,
              total_tokens: evt.total_tokens,
              prompt_tokens: evt.prompt_tokens,
              completion_tokens: evt.completion_tokens,
              cached_tokens: evt.cached_tokens,
            },
            evt.job_id,
          ) || tool,
          evt,
        )
      } else if (at === "tool_start") {
        keyOwningRow(
          addTool(
            evt.name,
            "tool",
            evt.args || { info: evt.detail },
            evt.job_id,
            _evtStartedTs(evt),
          ),
          evt,
        )
      } else if (at === "tool_done") {
        keyOwningRow(
          updateTool(
            evt.name,
            evt.result || evt.output || evt.detail,
            {
              tools_used: evt.tools_used,
              canvas_preview: evt.canvas_preview,
              change: evt.change,
            },
            evt.job_id,
          ),
          evt,
        )
      } else if (at === "tool_error") {
        keyOwningRow(
          updateTool(
            evt.name,
            resultWithError(evt.result, evt) || evt.detail,
            {
              error: true,
              interrupted: !!evt.interrupted,
              finalState: evt.final_state,
            },
            evt.job_id,
          ),
          evt,
        )
      } else if (at?.startsWith("subagent_tool_")) {
        subagentToolStep(at.replace("subagent_", ""), evt.tool || evt.name || "", evt)
      }

      // ── SessionStore format (persistent): direct type names ──
    } else if (t === "activity:screen_kept") {
      const call = _callOf(result, evt.job_id)
      if (call) call.screen = evt.screen
    } else if (t === "activity:drive_turn") {
      cur = null
      pushKeyed(_driveTurnMessage(evt, stableId("drv_"), ""), evt)
    } else if (t === "activity:interrupt" && evt.stopped_by) {
      cur = null
      const writtenBy = evt.written_by
      pushKeyed({ id: stableId("stop_"), role: "stopped", writtenBy, timestamp: "" }, evt)
    } else if (t === "activity:command_result" || t === "activity:command_error") {
      pushKeyed(loggedAnswer(evt, stableId("cmd_")), evt)
    } else if (t === "activity:page_message") {
      cur = null
      pushKeyed(_pageMessage(evt, stableId("h_"), ""), evt)
    } else if (t === "activity:wire_inbound") {
      // Persisted output-wiring delivery — shows up on history reload
      // so the user sees the same "Inbound from X" accordion they had
      // live, instead of a mystery "B started processing" with no
      // explanation.
      cur = null
      pushKeyed(
        {
          id: stableId("h_"),
          role: "wire_inbound",
          from: evt.from || evt.detail || "",
          to: evt.to || "",
          preview: evt.content_preview || "",
          withContent: evt.with_content !== false,
          turnIndex: evt.source_turn_index || 0,
          // Cross-site delivery flag — backend sets metadata.cross_node
          // on remote forwards via terrarium.broadcast.  The frontend
          // chips the entry with a "cross-site" badge.
          crossNode: !!(evt.cross_node || evt.metadata?.cross_node),
          timestamp: "",
        },
        evt,
      )
    } else if (t === "trigger_fired") {
      cur = null
      pushKeyed(_triggerMessage(evt, stableId("h_"), ""), evt)
    } else if (t === "tool_call") {
      const isCut = !!evt._history_truncated
      addTool(evt.name, "tool", evt.args || {}, jobOf(evt), _evtStartedTs(evt), isCut)
      if (cur) addHistoryKey(cur, evt)
    } else if (t === "tool_result") {
      const jobId = jobOf(evt)
      if (evt._history_key && jobId && !findToolByJobId(jobId)) {
        addTool(evt.name, "tool", {}, jobId)
      }
      updateTool(
        evt.name,
        resultWithError(evt.output, evt),
        {
          error: evt.error ? true : false,
          interrupted: !!evt.interrupted,
          finalState: evt.final_state,
          writtenBy: evt.written_by,
          output_meta: evt.output_meta,
          result_meta: evt.result_meta,
          metadata: evt.metadata,
          // Backend persists canvas_preview at the top level of the
          // tool_result event row (session/output._handle_tool_done).
          // Forward it so updateTool's resultMeta picks it up — that's
          // what the canvas store later reads (Feat 1).
          canvas_preview: pictures.named(evt.canvas_preview),
          change: evt.change,
          tool_metadata: evt.tool_metadata,
          output_cut: evt._history_truncated,
        },
        jobOf(evt),
      )
      const tool = jobId ? findToolByJobId(jobId) : null
      const owner = tool ? result.find((message) => message.parts?.includes(tool)) : cur
      if (owner) addHistoryKey(owner, evt)
    } else if (t === "subagent_call") {
      const tool = addTool(
        evt.name,
        "subagent",
        { task: evt.task || "" },
        evt.job_id,
        _evtStartedTs(evt),
      )
      tool.llm_name = evt.llm_name || ""
      tool.model = evt.model || ""
      if (cur) addHistoryKey(cur, evt)
    } else if (t === "subagent_result") {
      const tool =
        findSubagent(evt.name, evt.job_id) ||
        addTool(evt.name, "subagent", {}, evt.job_id, _evtStartedTs(evt))
      tool.llm_name = evt.llm_name || tool.llm_name || ""
      tool.model = evt.model || tool.model || ""
      keyOwningRow(
        updateTool(
          evt.name,
          resultWithError(evt.output, evt),
          {
            error: evt.error ? true : false,
            interrupted: !!evt.interrupted,
            finalState: evt.final_state,
            writtenBy: evt.written_by,
            tools_used: evt.tools_used,
            turns: evt.turns,
            duration: evt.duration,
            total_tokens: evt.total_tokens,
            prompt_tokens: evt.prompt_tokens,
            completion_tokens: evt.completion_tokens,
            cached_tokens: evt.cached_tokens,
          },
          evt.job_id,
        ) || tool,
        evt,
      )
    } else if (t === "subagent_token_usage") {
      // What a sub-agent without a result yet has used so far.
      const tool = evt.job_id ? findToolByJobId(evt.job_id) : null
      if (tool?.kind === "subagent" && !completedJobs.has(evt.job_id)) {
        tool.total_tokens = evt.total_tokens
        tool.prompt_tokens = evt.prompt_tokens
        tool.completion_tokens = evt.completion_tokens
        tool.cached_tokens = evt.cached_tokens
      }
    } else if (t === "subagent_tool") {
      subagentToolStep(evt.activity, evt.tool_name || "", evt)
    } else if (t === "channel_message") {
      const channelMessage = channelRow(evt, normalizeMessageContent(evt.content), stableId("ch_"))
      addHistoryKey(channelMessage, evt)
      result.push(channelMessage)
    } else if (t === "compact_summary" || t === "compact_complete") {
      // The answer being written goes on: the row stands where it started, or behind it.
      addHistoryKey(upsertCompactMessage(evt, "done"), evt)
    } else if (t === "compact_replace") {
      // Wave C state-bearing event. Used by replay_conversation and
      // by v1→v2 migration to mark the boundary where pre-compact
      // history was replaced with a summary. Render as a compact
      // bubble — NOT as a plain assistant message.
      cur = null
      addHistoryKey(upsertCompactMessage(evt, "done"), evt)
    } else if (t === "compact_start") {
      cur = null
      addHistoryKey(upsertCompactMessage(evt, "running"), evt)
    } else if (t === "background_result") {
      cur = null
      pushKeyed(
        {
          id: stableId("bgres_"),
          role: "bg_result",
          ...backgroundResultFields(evt),
          timestamp: "",
        },
        evt,
      )
    } else if (t === "compact_skipped") {
      // Terminal for a started round that didn't complete — without it
      // the bubble from compact_start spins forever on replay.
      const skipped = runningRow(result, evt.compact_round || evt.round || 0)
      if (skipped) {
        skipped.status = "skipped"
        Object.assign(skipped, { reason: evt.reason || "", ...writerOf(evt), ...whyOf(evt) })
      }
    } else if (t === "processing_error") {
      cur = null
      pushKeyed(
        {
          id: stableId("err_"),
          role: "error",
          errorType: evt.error_type || "Error",
          ..._stopFields(evt),
          content: evt.error || "",
          timestamp: "",
          ...(typeof evt.turn_index === "number" ? { turnIndex: evt.turn_index } : {}),
          ...(typeof evt.branch_id === "number" ? { branchId: evt.branch_id } : {}),
        },
        evt,
      )
    } else if (t === "file_note" && !questionIsShown(evt, events, branchSelection)) {
      continue
    } else if (t === "file_note") {
      cur = null
      pushKeyed({ id: stableId("note_"), role: "file_note", note: evt, timestamp: "" }, evt)
    } else if (t === "context_cleared") {
      cur = null
      pushKeyed(
        {
          id: stableId("clear_"),
          role: "clear",
          messagesCleared: evt.messages_cleared || 0,
          timestamp: "",
        },
        evt,
      )
    } else if (t === "assistant_image") {
      // Replay the image into the current assistant message so resumed
      // sessions (and plain history reloads) show it in place. Mirrors
      // the live `_handleAssistantImage` path so shape + meta match.
      const c = ensureCur()
      commitPendingReasoningRound(c)
      for (const p of c.parts || []) {
        if (p.type === "text") p._streaming = false
      }
      c.parts.push({
        type: "image_url",
        id: stableId("img_"),
        image_url: {
          url: evt.url,
          detail: evt.detail || "auto",
        },
        meta: {
          source_type: evt.source_type,
          source_name: evt.source_name,
          revised_prompt: evt.revised_prompt,
        },
      })
      addHistoryKey(c, evt)
    } else if (t === "assistant_reasoning") {
      const c = ensureCur()
      _insertReasoningSegments(
        c,
        evt._kt_assistant_segments || [],
        typeof evt.event_id === "number" ? `h_${evt.event_id}_r` : "h_reasoning_",
      )
      c._pendingReasoningCursor = undefined
      addHistoryKey(c, evt)
    } else if (t === "token_usage") {
      if (cur) cur._pendingReasoningCursor = cur.parts.length
    } else if (t === "processing_complete") {
      // skip
    }
  }

  // Determine which jobs are still pending (started but no done/error).
  // Mark them as "running" so live WS events can update them.
  for (const jobId of completedJobs) delete pendingJobs[jobId]
  for (const job of Object.values(pendingJobs)) job.startedAt ??= Date.now()
  for (const [jobId, toolPart] of Object.entries(startedJobs)) {
    if (pendingJobs[jobId]) {
      toolPart.status = "running"
      toolPart.startedAt = pendingJobs[jobId].startedAt
      if (toolPart.children) {
        for (const child of toolPart.children) {
          if (child.status === "done" && !child.result) {
            child.status = "running"
          }
        }
      }
    }
  }

  // Sub-agents are async / often background — ``addTool`` defaults
  // their initial status to "running" so a rebuild that walks the
  // stream before the (eventual) ``subagent_result`` arrives leaves
  // them as "running" rather than "done with no result". A missing
  // terminal means *still running*; the backend emits a terminal (real
  // or synthetic) once the job is actually done or interrupted.

  endLeftOpen(result)

  // Clean up empty parts
  for (const msg of result) {
    if (msg.parts?.length === 0) delete msg.parts
  }

  // Branch navigator placement is determined per turn by *content*
  // grouping of the available branches:
  //
  //   - All branches share the SAME user_message content
  //     → regen-style branching. Navigator on the assistant bubble.
  //   - Branches have DIFFERENT user_message content
  //     → edit-style branching. Navigator on the user bubble.
  //   - Mixed (some same, some different)
  //     → both navigators surface independently: a user-level one
  //       between user contents, plus an assistant-level one between
  //       regens of the currently-selected user content.
  //
  // This mirrors the user's mental model: regen produces an assistant
  // alternative, edit produces a user alternative; placing the
  // chevrons anywhere else creates phantom navigators.
  const userContentByBranch = new Map() // ti -> Map(branch_id -> content)
  for (const evt of events) {
    if (evt?.type !== "user_message" && evt?.type !== "user_input") continue
    const ti = evt.turn_index
    const bi = evt.branch_id
    if (typeof ti !== "number" || typeof bi !== "number") continue
    let perTurn = userContentByBranch.get(ti)
    if (!perTurn) {
      perTurn = new Map()
      userContentByBranch.set(ti, perTurn)
    }
    if (!perTurn.has(bi)) {
      const c = evt.content
      perTurn.set(bi, typeof c === "string" ? c : JSON.stringify(c ?? ""))
    }
  }

  function _userGroupsForTurn(ti) {
    const info = byTurn.get(ti)
    if (!info) return null
    const contents = userContentByBranch.get(ti) || new Map()
    const groups = []
    for (const branch of info.branches) {
      const content = contents.get(branch) ?? ""
      const existing = groups.find((g) => g.content === content)
      if (existing) existing.branches.push(branch)
      else groups.push({ content, branches: [branch] })
    }
    return groups
  }

  // Walk events grouped to result messages by turn so each rendered
  // user bubble can be tagged with the right turn_index.
  // Dedup user_input + user_message — the renderer only emits one
  // role=user message per (turn, branch).
  const userTurnsForResult = []
  const seenUserKey = new Set()
  for (const evt of events) {
    const eid = evt?.event_id
    if (typeof eid === "number" && (!liveIds.has(eid) || replacedIds.has(eid))) continue
    const ti = evt?.turn_index
    const bi = evt?.branch_id
    if (typeof ti !== "number") continue
    if ((evt.type === "user_input" || evt.type === "user_message") && !isRestartNote(evt)) {
      const key = `${ti}/${bi}`
      if (seenUserKey.has(key)) continue
      seenUserKey.add(key)
      userTurnsForResult.push(ti)
    }
  }

  function _syncUserNav(msg, ti) {
    const groups = _userGroupsForTurn(ti)
    if (!groups || groups.length <= 1) {
      // Paged replay merges into stable rows; omitted fields retain their old values.
      msg.branchAnchor = undefined
      msg.userGroupCount = undefined
      msg.currentUserGroupIdx = undefined
      msg.userGroupBranches = undefined
      msg.branches = undefined
      msg.currentBranch = undefined
      msg.latestBranch = undefined
      return
    }
    const sel = branchSelection.get(ti)
    let groupIdx = groups.findIndex((g) => g.branches.includes(sel))
    if (groupIdx < 0) groupIdx = 0
    msg.branchAnchor = "user"
    msg.userGroupCount = groups.length
    msg.currentUserGroupIdx = groupIdx
    // Branch ids representing each group (we pick the highest in each
    // group as the "default" target when chevroning across groups so
    // switching lands on the latest regen of the destination edit).
    msg.userGroupBranches = groups.map((g) => Math.max(...g.branches))
    msg.branches = [...(byTurn.get(ti)?.branches || [])]
    msg.currentBranch = sel
    msg.latestBranch = byTurn.get(ti)?.latestBranch
  }

  function _syncAssistantNav(msg, ownsResponse) {
    const ti = msg.turnIndex
    const groups = ownsResponse && typeof ti === "number" ? _userGroupsForTurn(ti) : null
    const sel = branchSelection.get(ti)
    const group = groups?.find((g) => g.branches.includes(sel)) || groups?.[0]
    if (!group || group.branches.length <= 1) {
      // Paged replay merges into stable rows; omitted fields retain their old values.
      msg.branchAnchor = undefined
      msg.assistantBranchCount = undefined
      msg.currentAssistantIdx = undefined
      msg.assistantBranches = undefined
      msg.branches = undefined
      msg.currentBranch = undefined
      msg.latestBranch = undefined
      return
    }
    msg.branchAnchor = "assistant"
    msg.assistantBranchCount = group.branches.length
    msg.currentAssistantIdx = group.branches.indexOf(sel)
    msg.assistantBranches = [...group.branches]
    msg.branches = [...group.branches]
    msg.currentBranch = sel
    msg.latestBranch = Math.max(...group.branches)
  }

  let userMsgIdx = 0
  for (const [index, msg] of result.entries()) {
    if (msg.role === "user") {
      if (msg.injectedMidTurn) continue
      const ti = typeof msg.turnIndex === "number" ? msg.turnIndex : userTurnsForResult[userMsgIdx]
      msg.userPosition = userMsgIdx
      userMsgIdx += 1
      // Always stamp turnIndex on the message so the regen / edit
      // buttons can target THIS turn — even when there's no
      // <x/N> navigator yet (single-branch turns). Without this,
      // regenerate falls through to the conversation tail and
      // retries on a non-tail message silently target the last
      // message instead of the clicked one.
      if (typeof ti === "number") {
        msg.turnIndex = ti
        _syncUserNav(msg, ti)
      }
    } else if (msg.role === "assistant") {
      _syncAssistantNav(msg, msg.parts?.length > 0)
    } else if (msg.role === "error") {
      msg.isResponse = _errorOwnsResponse(result, index, msg.turnIndex, msg.branchId)
      _syncAssistantNav(msg, msg.isResponse)
    }
  }

  for (let i = 0; i < result.length; ) {
    const anchor = untaggedTurn.get(result[i])
    let at = -1
    if (anchor != null)
      for (let j = 0; j < result.length; j++) if (result[j].turnIndex === anchor) at = j
    if (anchor == null || at <= i) {
      i += 1
      continue
    }
    let end = i + 1
    while (end < result.length && !(result[end].turnIndex > 0)) end += 1
    const segment = result.splice(i, end - i)
    at = -1
    for (let j = 0; j < result.length; j++) if (result[j].turnIndex === anchor) at = j
    const insertAt = at < 0 ? i : at + 1
    result.splice(insertAt, 0, ...segment)
    i = insertAt + segment.length
  }
  _placeAwayNotes(result, branchSelection)

  return {
    messages: result,
    pendingJobs,
    events,
    // The assistant row the log leaves open: later output of its turn continues it.
    openRow: cur,
    branchMetadata: prepared.branchMetadata,
    branchMeta: { byTurn, branchSelection },
  }
}

function _parseArgs(args) {
  if (!args) return {}
  if (typeof args === "string") {
    try {
      return JSON.parse(args)
    } catch {
      return { raw: args }
    }
  }
  return args
}

/**
 * Chat store options. The same options block is fed into a Pinia
 * factory below — one store per scope id (creature_id /
 * terrarium_id) — so multiple ``AttachTab`` components in the macro
 * shell can each own their own messages, WebSocket, and tab state
 * without colliding on the shared singleton that v1 used. See
 * ``platform/scope/useScope.js`` for the lifecycle contract.
 */
const _chatStoreOptions = {
  state: () => ({
    /** @type {Object<string, import('@/platform/api/api').ChatMessage[]>} */
    messagesByTab: {},
    /** @type {Record<string, Record<string, object>>} Per-tab inline ``<ui>`` block state by ``turn:branch:block`` */
    inlineUiStateByTab: {},
    /** @type {number} Grows whenever a creature's memory may say something else. */
    memoryRevision: 0,
    /** @type {string | null} */
    activeTab: null,
    // The conversation that was read, while its creature is not back yet.
    _awaitedTab: null,
    /** @type {string | null} The conversation beside the active one, see chatSecondTab.js. */
    secondTab: null,
    secondTabShown: false,
    shownTabs: [],
    /** @type {string[]} */
    tabs: [],
    /**
     * Per-tab processing flag. ``processingByTab[tab]`` is true while
     * that specific creature/root is mid-stream. Replaces the previous
     * global ``processing`` boolean — which made tab A's interrupt
     * button appear on tab B and dropped the indicator on every tab
     * switch until the next chunk arrived. UI components should read
     * the ``processing`` getter (active-tab short-cut) or probe
     * ``processingByTab[tab]`` directly when they care about a
     * specific creature.
     * @type {Object<string, boolean>}
     */
    processingByTab: {},
    /** What the server said last about that, see `inbound/work.js`.
     *  @type {Object<string, {on: boolean, at: number, expected?: boolean}>} */
    _workByTab: {},
    /** @type {Object<string, boolean>} Whether the last turn of each creature was stopped before its end */
    stoppedByTab: {},
    modelRecoveryByTab: {},
    // Tab -> the wait for a model's service that does not answer, `{service, at, try, of, who}`.
    outageByTab: {},
    // Tab -> its requests that a service has not begun to answer, `[{service, waits_since, how, job}]`.
    silenceByTab: {},
    // Tab -> what it passed on by wire and another machine has not got yet, `[{turn, to, machine}]`.
    outputsWaitingByTab: {},
    toolArgsProgressByTab: {},
    // Tab -> what a tool call writes for the user to see, see `tools/toolDraft.js`.
    toolDraftByTab: {},
    /** @type {Object<string, {prompt: number, completion: number, total: number, cached: number, cost: object}>} Per-source token usage and its cost */
    tokenUsage: {},
    /**
     * Latest CUMULATIVE token snapshot per sub-agent ``job_id``. The
     * backend emits ``subagent_token_update`` / ``subagent_result`` as
     * running totals for one job (never per-turn deltas) and NEVER folds
     * a sub-agent's spend into its parent creature's ``token_usage``, so
     * the session total is ``sum(tokenUsage) + sum(subagentUsageByJob)``
     * with no double-count. Keyed by job so re-emitted snapshots replace
     * (not add) — see ``sessionTokenTotals`` (UXI-03).
     * @type {Object<string, {prompt: number, completion: number, total: number, cached: number}>}
     */
    subagentUsageByJob: {},
    /** What the server counted for all sub-agents of the session, see `keepSubagentUsage`. */
    savedSubagentUsage: null,
    /** Creatures that left, `{name, prompt, completion, cached, total, cost}`, by the same answer. */
    leftUsage: [],
    /** Rows by creature that the page showed while this session had another id, see `takeSeen`. */
    seenByName: {},
    /** @type {Object<string, {name: string, type: string, startedAt: number}>} Running background jobs */
    runningJobs: {},
    /** @type {Object<string, number>} Unread message counts per tab */
    unreadCounts: {},
    /** Conversations with agents outside KT. */
    guestTabs: [],
    /** @type {Object<string, string>} The first message of a channel that came while it was not shown */
    firstUnreadByTab: {},
    /** @type {Object<string, object[]>} What is attached to the draft of each conversation */
    composerFilesByTab: shallowReactive({}),
    /** @type {?{tab: string, message?: string, answerTo?: string}} A chat being opened, at a message or at its answer to one */
    landing: null,
    attentionByTab: {},
    /**
     * Per-tab raw event log cached from the last ``getHistory`` so
     * branch navigation can re-replay without a network round-trip.
     * @type {Object<string, any[]>}
     */
    eventsByTab: {},
    /**
     * Per-tab branch selection: ``{turnIndex: branchId}``. Empty
     * means "use latest branch for every turn" (the default).
     * @type {Object<string, Object<number, number>>}
     */
    branchViewByTab: {},
    /** Grows whenever a tab's pearls may differ from the list last read. */
    pearlRevisionByTab: {},
    /** The ids of the pearl versions that were made while this page listened. */
    pearlVersionsHeard: {},
    /** Tabs that show versions the user chose and the creature does not go on with. */
    _browsedBranchByTab: {},
    /** The version of each turn that the creature goes on with, as last told. */
    _servedBranchByTab: {},
    /** Per-tab branch operation state for regenerate/edit UX. */
    branchOperationByTab: {},
    /** Last branch operation error, keyed by tab. */
    branchOperationErrorByTab: {},
    commandInventoryByTab: {},
    commandInventoryRevisionByTab: {},
    _commandInventoryFetchedAtByTab: {},
    _commandInventoryGenerationByTab: {},
    _commandInventoryRequestByTab: {},
    _slashTargetByTab: {},
    _localCommandResultsByTab: {},
    _pendingCommandResultContextsByTab: {},
    _commandResultDispatchSeq: 0,

    /** Primary creature session metadata, including runtime and config identities. */
    sessionInfo: {
      sessionId: "",
      model: "",
      llmName: "",
      agentName: "",
      configName: "",
      configRef: "",
      compactThreshold: 0,
      contextLimit: 0,
      // Lab cluster site that hosts this session ("_host" or
      // worker-id). Set from the session payload at attach time.
      homeNode: "_host",
    },
    /**
     * Per-creature model info, keyed by tab/source name (WS
     * ``session_info`` events carry the emitting creature's name as
     * ``source``). ``sessionInfo`` above only tracks the PRIMARY
     * creature — before this map existed, every display surface read
     * the global object, so switching to another creature's tab kept
     * showing the primary's model.
     * @type {Object<string, {model: string, llmName: string, configName: string, configRef: string, maxContext: number, contextWindow: number | null, compactThreshold: number, given: object | null}>}
     */
    modelByTab: {},
    /** Per-creature backend capability flags, keyed by tab/source
     * name, mirroring ``modelByTab``. ``history_edit === false``
     * means the creature cannot mutate its conversation history
     * (external harness creatures); a missing entry or a missing
     * ``capabilities`` field means SUPPORTED (older backends).
     * @type {Object<string, {history_edit?: boolean} | null>}
     */
    capabilitiesByTab: {},
    creatureIdsByTab: {},
    /** What each creature is called now, by the ids it has and had. */
    creatureNames: {},
    _socketTab: null,
    /** Real creature name behind the ``root`` tab alias (recipe
     *  terrariums), so source-keyed WS events also refresh the
     *  ``root`` entry. @type {string | null} */
    _rootSourceName: null,
    /** Reactive tick counter - incremented every second when jobs are running */
    _jobTick: 0,
    /** @type {number | null} */
    _jobTimer: null,
    /** @type {string | null} */
    _instanceId: null,
    /** Saved-host identity of the current live binding; null denotes same-origin. */
    _instanceHostId: null,
    _instanceRuntimeScope: getRuntimeScope(),
    /** Canonical graph id for the active instance. For terrarium-typed
     *  instances this is the routing key for ``terrariumAPI`` and the
     *  ``/ws/sessions/{gid}/creatures/{target}/chat`` URL. For solo
     *  creatures it equals ``_instanceId``. Tracked separately so
     *  ``/instances/<creature_id>`` URLs keep working after the
     *  graph grows past one member (the URL id is the creature id,
     *  but the routing id must be the graph id). */
    _instanceGraphId: null,
    /** @type {string | null} */
    _instanceType: null,
    /** @type {WebSocket | null} Single WS for the instance */
    _ws: null,
    /** @type {ReturnType<typeof comeBack> | null} When the lost socket is opened again. */
    _comesBack: null,
    /** @type {(() => void) | null} Opens the socket that was lost last once more. */
    _openAgain: null,
    /** @type {(() => void) | null} Ends the wait for the session's machine. */
    _machineWatchStop: null,
    /** @type {boolean} No connection was open yet since the session was opened here. */
    awaitsFirstConnection: false,
    // The history that was asked for while the first connection was made, as `{ tab, done }`.
    _firstRead: null,
    /** @type {ReturnType<typeof watchSocket> | null} Finds out that the connection is dead. */
    _socketWatch: null,
    /** @type {(() => void) | null} */
    _silenceWatchStop: null,
    /** Whether the creature's machine spoke over the present connection. */
    _chatHeard: false,
    /** @type {number | null} Timer that asks again for the messages that wait. */
    _reviewTimer: null,
    /** @type {boolean} The user was told that the machine left; until the next frame. */
    _machineLeftTold: false,
    /** @type {boolean} Whether this host owns automatic reconnect policy. */
    _autoReconnect: true,
    /** Connection status for the single instance WS. Used by the UI to
     *  show "reconnecting" banners. "open" | "reconnecting" | "closed" */
    wsStatus: "closed",
    _historyLoaded: false,
    /**
     * Per-tab user-message queue. Messages submitted while the target
     * tab is mid-stream sit here until ``_promoteQueuedMessages`` flushes
     * them into the main message list — and they MUST be tab-scoped so
     * typing into tab A while tab A's agent is busy does not show a
     * "queued" banner on tabs B/C the user happens to look at.
     * @type {Object<string, Array<{id: string, content: string, timestamp: string}>>}
     */
    queuedMessagesByTab: {},
    // Open questions of turns that are not loaded, as messages.
    questionsBesideByTab: {},
    /** @type {Object<string, object>} Answers that are not sent yet, by question. */
    answersOut: {},
    // Events the backend holds for the next round of a tab's creature; see
    // ``features/chat/store/inbound/waitingEvents.js``. Never part of the transcript.
    waitingByTab: {},
    /** Tabs whose session file cannot be written now. */
    unsavedByTab: {},
    // Tabs whose creature is on a machine that is away, with that machine; see ``away.js``.
    awayByTab: {},
    /** Tabs of creatures of the server's computer whose session file cannot be read. */
    unreadTabs: [],
    // The machine of each creature that is there, and the machines the open socket reaches.
    _machineByTab: {},
    _machinesOnSocket: null,
    // Tabs whose creature was in the session and is not any more.
    tabsLeft: [],
    /** @type {number} Monotonic token to ignore stale history/WS callbacks after instance switches */
    _instanceGeneration: 0,
    /** @type {Record<string, {active: boolean, expectedBranchByTurn?: Record<string, number>}>} Tabs needing canonical replay after regen/edit streaming finishes */
    _branchResyncPendingByTab: {},
    /** @type {Record<string, number>} Debounce timers for post-branch history resync */
    _branchResyncTimers: {},
    /** @type {Record<string, number>} Per-tab monotonic history-request id; a resync whose id is stale when it resolves has been superseded */
    _historyRequestSeqByTab: {},
    /** @type {Record<string, string>} Latest branch request for each open target; retained across WS idle. */
    _branchRequestIdByTab: {},
    /** @type {Record<string, number>} Changes of a tab whose place in the log is not known: those this page made itself */
    _historyMutationSeqByTab: {},
    /** @type {Record<string, number>} Per-tab place in the log of the live frame shown last */
    _shownPositionByTab: {},
    _copyShownByTab: {},
    /** @type {Record<string, number>} How often the history of a tab was asked for again, being out of date before it came */
    _readsAgainByTab: {},
    /** The tab a numbered frame is being shown in, null between frames */
    _tabOfNumberedFrame: null,
    historyPageByTab: {},
    /** @type {Record<string, number>} Per-tab log position the shown history covers; logged frames up to it are already on screen */
    _historyPositionByTab: {},
    /** @type {Record<string, object[]>} Frames that arrived while a tab's history is being read, applied after it */
    _heldFramesByTab: {},
    /**
     * Per-tab raw text seen on the current turn's WS stream. Deliberately
     * branch-agnostic — notification summaries describe the turn that just
     * completed, not the branch the user is viewing — and reset on each
     * ``processing_start`` so a text-less turn can never surface a stale
     * preview from an earlier turn.
     */
    _attentionStreamTextByTab: {},
    /** @type {Record<string, number>} Per-tab watermark: max event_id last applied by a resync; a lower-max response is stale (branch ops exempt) */
    _appliedMaxEventIdByTab: {},
    /**
     * Per-tab streaming target — the (turn_index, branch_id) the
     * backend is currently writing to. Set by ``regenerateLastResponse`` /
     * ``editMessage`` BEFORE the new chunks land, cleared on
     * ``processing_end``. Two consumers:
     *
     * 1. WS frame routing — text / tool_* / subagent_* frames carry a
     *    ``branch_id`` (backend-tagged in studio/node/attach/event_stream.py).
     *    Frames whose ``branch_id`` doesn't match the user's currently-
     *    viewed branch for the streaming turn are dropped from the live
     *    mutation path — they would otherwise corrupt the sibling
     *    branch the user actually has on screen. The events are still
     *    persisted by SessionOutput, so a switch back to the streaming
     *    branch resyncs the missed content.
     *
     * 2. KohakUwUing visibility — only shown when the viewed branch IS
     *    the one currently generating; the indicator follows the
     *    running branch, not the tab.
     * @type {Record<string, {turnIndex: number, branchId: number} | null>}
     */
    _streamingBranchByTab: {},
    /**
     * Complete selected path captured at the first idle-to-processing send,
     * held until streaming coordinates arrive.
     * @type {Record<string, Array<[number, number]>>}
     */
    _pendingBranchPathByTab: {},
    /**
     * Tabs whose interrupt promoted queued messages the backend had
     * confirmed (``backendQueued``), so the interrupted turn's
     * ``processing_end`` may be followed by a fresh turn. ``ids`` are the
     * confirmed queued eventIds at the moment the interrupt activity
     * arrived; ``holding`` turns true when that turn's ``processing_end``
     * is reached, keeping ``processingByTab`` true (and history snapshots
     * paused) until the follow-up turn's ``processing_start``, or until
     * the last id is cancelled, idle or an error releases it, or a history
     * read made during the hold reports the creature idle or gone.
     * @type {Record<string, {ids: string[], holding: boolean}>}
     */
    _queuedFollowUpByTab: {},
  }),

  getters: {
    /** The machine of the session, while it is away and its chat says nothing; else "". */
    awayMachine: (state) => {
      const home = state.sessionInfo?.homeNode || "_host"
      if (home === "_host" || state._chatHeard) return ""
      const id = state._instanceGraphId || state._instanceId
      return useClusterStore().awayOf(id, home)?.nodeId || ""
    },
    /** Tab -> row id -> the machines that miss the text of that row, see `waitsByRow`. */
    outputWaitsByRow: (state) =>
      Object.fromEntries(
        Object.entries(state.outputsWaitingByTab).map(([tab, outputs]) => [
          tab,
          waitsByRow(state.messagesByTab[tab], outputs),
        ]),
      ),
    /** Whether the cluster store knows the session's machine as away or silent. */
    machineMissing: (state) => {
      const home = state.sessionInfo?.homeNode || "_host"
      const cluster = useClusterStore()
      if (home === "_host" || !cluster.isCluster) return false
      const id = state._instanceGraphId || state._instanceId
      return Boolean(cluster.awayOf(id, home) || cluster.isSilent(home))
    },
    /** Whether the process of this computer's creatures takes connections, where it matters. */
    ownNodeReady: (state) =>
      (state.sessionInfo?.homeNode || "_host") !== "_host" ||
      useNodeProcessStore().status.state === "ready",
    currentMessages: (state) => {
      if (!state.activeTab) return []
      return state.messagesByTab[state.activeTab] || []
    },
    /**
     * What all sub-agents used: their jobs as seen here, or the saved
     * session's when that is more (this page loads only a part of the history).
     */
    subagentUsage: (state) => {
      const seen = sumUsage(Object.values(state.subagentUsageByJob || {}))
      const saved = state.savedSubagentUsage
      if (!saved || saved.total < seen.total) return seen
      return saved.total > seen.total || madeMedia(saved.cost) > madeMedia(seen.cost) ? saved : seen
    },
    /** `tokenUsage` without those the server counts as having left. */
    presentUsage: (state) => {
      const left = new Set((state.leftUsage || []).map((one) => one.name))
      const here = ([tab]) => !left.has(tab === "root" ? state._rootSourceName : tab)
      return Object.fromEntries(Object.entries(state.tokenUsage || {}).filter(here))
    },
    /**
     * Session token totals INCLUDING sub-agents and creatures that left:
     * every creature's own usage (parent-controller LLM only) plus that of
     * the sub-agents. The two are disjoint on the backend, so this counts
     * each exactly once (UXI-03).
     */
    sessionTokenTotals() {
      const own = [...Object.values(this.presentUsage), ...(this.leftUsage || [])]
      return sumUsage([...own, this.subagentUsage])
    },
    hasRunningJobs: (state) => Object.keys(state.runningJobs).length > 0,
    // Jobs owned by one tab must not light up indicators / stop
    // buttons in every other tab. Legacy entries without a tab stamp
    // stay visible everywhere.
    runningJobCountForTab: (state) => (tab) =>
      Object.values(state.runningJobs).filter((j) => !j.tab || !tab || j.tab === tab).length,
    /**
     * Back-compat shim — true when the active tab is processing. Most
     * UI code that used to read ``chat.processing`` actually wanted
     * "is the tab I'm looking at streaming?", which is exactly this.
     * Escape key, interrupt-button visibility, processing banner all
     * pull from here. Components that need a specific tab's state
     * (e.g. unread-badge logic) should read
     * ``chat.processingByTab[tab]`` directly.
     */
    processing: (state) => (state.activeTab ? !!state.processingByTab[state.activeTab] : false),
    /** The conversations on screen: the active one, the one beside it and those shown elsewhere. */
    visibleTabs: (state) =>
      [state.activeTab, state.secondTabShown ? state.secondTab : null, ...state.shownTabs].filter(
        Boolean,
      ),
    /** True when any tab is currently streaming. */
    anyProcessing: (state) => Object.values(state.processingByTab).some(Boolean),
    /**
     * Per-tab queued-message accessor. Templates that previously read
     * ``chat.queuedMessages`` should switch to ``chat.activeQueuedMessages``
     * so the "Queued" banner only appears on the tab where the message
     * is waiting — typing into tab A's busy stream must not surface a
     * banner on tab B.
     */
    activeQueuedMessages: (state) => {
      const tab = state.activeTab
      if (!tab) return []
      return state.queuedMessagesByTab[tab] || []
    },
    /**
     * True when the active tab is currently generating AND the user is
     * viewing the very branch that's being generated. The "KohakUwUing..."
     * label binds to this — a regen / edit-rerun that opens branch 2 is
     * still generating in the background when the user clicks <1/2> to
     * see the old branch, but the label belongs to branch 2 (the running
     * one), not the bubble on screen. Without this gate the label would
     * mis-attach to whichever branch happens to be visible.
     *
     * Defaults to plain ``processing`` when no streaming-branch target
     * is set (legacy bursts, tail regens that don't carry branch info).
     */
    viewingRunningBranch() {
      return this.viewsRunningBranch(this.activeTab)
    },
    /** `viewingRunningBranch` of any tab. */
    viewsRunningBranch: (state) => (tab) => {
      if (!tab || !state.processingByTab[tab]) return false
      const target = state._streamingBranchByTab[tab]
      if (!target) return true
      const view = state.branchViewByTab[tab]
      if (
        !_branchMatchesViewedAncestors(
          state.eventsByTab[tab],
          view,
          target.turnIndex,
          target.branchId,
          target.parentBranchPath,
        )
      )
        return false
      // No explicit override means "latest branch" — the latest branch
      // for the streaming turn IS the streaming branch, since the
      // backend always opens a fresh max_branch+1. So an unset view
      // implies the user is on the running branch.
      if (!view || !Object.prototype.hasOwnProperty.call(view, target.turnIndex)) {
        return true
      }
      return view[target.turnIndex] === target.branchId
    },
    /**
     * Model info for the ACTIVE tab's creature, falling back to the
     * session-level (primary creature) values when the per-tab entry
     * hasn't been populated yet. Numeric fields treat 0 as unknown.
     */
    activeCreatureInfo(state) {
      const tab = state.activeTab
      const info = (tab && state.modelByTab[tab]) || {}
      return {
        model: info.model || state.sessionInfo.model || "",
        // The name that the session has is that of another model.
        llmName: info.llmName || (info.model ? "" : state.sessionInfo.llmName) || "",
        configName: info.configName || state.sessionInfo.configName || "",
        configRef: info.configRef || state.sessionInfo.configRef || "",
        maxContext: info.maxContext || state.sessionInfo.maxContext || 0,
        contextWindow: info.contextWindow || state.sessionInfo.contextWindow || null,
        compactThreshold: info.compactThreshold || state.sessionInfo.compactThreshold || 0,
      }
    },
    activeModelInfo() {
      return this.activeCreatureInfo
    },
    /** True when the tab's creature can mutate its conversation history
     *  (edit / regenerate / rewind). Absent capabilities mean supported —
     *  older backends and remote fallbacks never had the field. A creature
     *  that left the session cannot. */
    historyEditSupported: (state) => (tab) => {
      if (!tab) return true
      if (state.tabsLeft.includes(tab)) return false
      return state.capabilitiesByTab[tab]?.history_edit !== false
    },
    /**
     * Canonical display form of the ACTIVE tab's model, preferring the
     * ``provider/name[@variations]`` identifier so every display surface
     * shows the same string the user types into ``/model``. Falls back
     * to the raw API model id when ``llm_name`` hasn't been populated
     * yet (very first moments before the session_info event arrives).
     */
    modelDisplay() {
      const info = this.activeModelInfo
      return info.llmName || info.model || ""
    },
    /** Active creature target for per-creature endpoints. Returns the
     *  active tab name when the user is on a creature tab (not a
     *  channel tab). Used by side panels (memory, env, …) to
     *  route to the correct creature within the session. */
    terrariumTarget: (state) => {
      const tab = state.activeTab
      if (!tab || tab.startsWith("ch:")) return null
      return tab
    },
  },

  actions: {
    ...inlineUiActions,
    ...widgetStateActions,
    ...chatNameActions,
    ...secondTabActions,
    ...queueChangeActions,
    ...shownTabActions,
    ...guestWordsActions,
    ...awayActions,
    ...workActions,
    ...unansweredActions,
    ...answerActions,
    isWorkspaceMovePending(runtimeId) {
      return useConversationsStore().isPwdChangePending(
        runtimeId,
        this._instanceRuntimeScope ?? getRuntimeScope(),
      )
    },
    _setEvents(tab, events) {
      if (!tab) return
      this.eventsByTab[tab] = markRaw(Array.isArray(events) ? events : [])
    },
    markAttentionRead(tabKey) {
      if (!this.attentionByTab[tabKey]) return
      this.attentionByTab[tabKey] = markAttentionRead(this.attentionByTab[tabKey])
      publishAttention(scopeOfStoreId(this.$id) || "default", tabKey, this.attentionByTab[tabKey])
    },
    attentionSummary(tabKey) {
      return attentionSummary(this.attentionByTab[tabKey] || createAttentionState())
    },
    /**
     * Public resync — re-fetch and rebuild the active tab's history.
     * Idempotent and cheap; safe to call from focus-change listeners,
     * chat panel re-activations, or programmatically. Soft-fails on
     * network errors so the UI doesn't flap on transient blips.
     */
    async refreshHistory(tab = this.activeTab) {
      if (!this._instanceId || !tab) return false
      try {
        return await this._resyncHistory(tab)
      } catch {
        return false
      }
    },

    initForInstance(instance, options = {}) {
      const { initialTab = null, autoReconnect = true } = options
      const hostId = useHostsStore().activeHostId
      const runtimeScope = getRuntimeScope()
      const hostChanged =
        this._instanceHostId !== hostId || this._instanceRuntimeScope !== runtimeScope
      // A solo creature that grew via group_add_node is reported by
      // the backend as ``terrarium`` after the second creature joins.
      // Without this type-change check the chat store stays in
      // creature mode forever — which is why the chat panel never
      // surfaces the new peers' tabs even though the polling loop
      // has the up-to-date ``instance`` shape.
      const typeChanged = this._instanceId === instance.id && this._instanceType !== instance.type
      // Preserve the previously-focused tab across any re-init (type
      // flip OR canonical-id swap). When a solo creature gains a peer,
      // the URL/tab handle stays as the creature_id but the canonical
      // ``instance.id`` flips to the graph_id — both code paths reach
      // the full re-init below, and in both cases the user is still
      // chatting with the original creature; defaulting to ``creatures[0]``
      // (sorted by creature_id) would yank focus to whichever creature
      // happens to sort first.
      const willReInit = !this._ws || this._instanceId !== instance.id || typeChanged || hostChanged
      const preservedActiveTab =
        willReInit && !hostChanged ? this._awaitedTab || this.activeTab : null
      if (this._instanceId === instance.id && this._ws && !typeChanged && !hostChanged) {
        syncRoster(this, instance)
        if (initialTab && initialTab !== this.activeTab) {
          this.openTab(initialTab)
        }
        // Same instance, WS already up: live WS frames stream new events, so
        // only tabs that just changed owner reload history inside syncRoster.
        // One that waits to be opened again has its session back by now.
        this._comesBack?.now()
        return
      }
      if (this._instanceId !== instance.id || hostChanged) releaseRoster(this)
      if (this._instanceId !== instance.id) this._forgetSentInputs()
      this._cleanup()
      this.awaitsFirstConnection = true
      const generation = ++this._instanceGeneration
      this._instanceId = instance.id
      this._instanceHostId = hostId
      this._instanceRuntimeScope = runtimeScope
      this._instanceGraphId = instance.graph_id || instance.id
      this._instanceType = instance.type
      this._autoReconnect = autoReconnect
      this.tabs = []
      this.messagesByTab = {}
      this.inlineUiStateByTab = {}
      this.tokenUsage = {}
      this.subagentUsageByJob = {}
      this.savedSubagentUsage = null
      this.leftUsage = []
      this.runningJobs = {}
      this.unreadCounts = {}
      this.firstUnreadByTab = {}
      this.attentionByTab = {}
      this._attentionStreamTextByTab = {}
      removeAttentionScope(scopeOfStoreId(this.$id) || "default")
      this.queuedMessagesByTab = {}
      this.questionsBesideByTab = {}
      this.waitingByTab = {}
      this.unsavedByTab = {}
      this.awayByTab = {}
      this.unreadTabs = []
      this._machineByTab = {}
      this._machinesOnSocket = null
      this.tabsLeft = []
      this.processingByTab = {}
      this._workByTab = {}
      this.modelRecoveryByTab = {}
      this.outageByTab = {}
      this.silenceByTab = {}
      this.outputsWaitingByTab = {}
      this.toolArgsProgressByTab = {}
      this.toolDraftByTab = {}
      this._branchResyncPendingByTab = {}
      this._streamingBranchByTab = {}
      this._pendingBranchPathByTab = {}
      this._queuedFollowUpByTab = {}
      this.commandInventoryByTab = {}
      this.commandInventoryRevisionByTab = {}
      this._commandInventoryFetchedAtByTab = {}
      this._commandInventoryGenerationByTab = {}
      this._commandInventoryRequestByTab = {}
      this._slashTargetByTab = {}
      this._localCommandResultsByTab = {}
      this._pendingCommandResultContextsByTab = {}
      this._commandResultDispatchSeq = 0
      this._clearBranchResyncTimers()
      this.sessionInfo = {
        sessionId: instance.session_id || instance.id || "",
        model: instance.model || "",
        llmName: instance.llm_name || instance.model || "",
        agentName: instance.creatures?.[0]?.name || "",
        configName: instance.creature_config_name || instance.creatures?.[0]?.config_name || "",
        configRef: instance.config_ref || instance.creatures?.[0]?.config_ref || "",
        compactThreshold: instance.compact_threshold || 0,
        contextLimit: instance.context_limit || 0,
        maxContext: instance.max_context || 0,
        contextWindow: instance.context_window || null,
        // Cluster site this session runs on.  Backend payload now
        // carries ``home_node`` at both the session and per-creature
        // level (lifecycle.py).  Default ``_host`` keeps standalone
        // semantics intact.
        homeNode: instance.home_node || instance.creatures?.[0]?.home_node || "_host",
      }

      // Seed per-creature model info from the instance payload so
      // non-primary tabs show THEIR creature's model before any WS
      // session_info event arrives. The ``root`` tab aliases the
      // privileged creature; mirror its entry and remember the real
      // name so source-keyed WS events refresh both.
      this.modelByTab = {}
      this.capabilitiesByTab = {}
      syncRoster(this, instance, true)
      this.takeKeptMessages()
      this.takeKeptAnswers()

      // Reset status store too. Actions run detached from any Vue
      // setup context, so ``injectScope()`` would return null —
      // recover scope from this store's ``$id`` (registered as
      // ``chat:<scope>``) and pass it explicitly.
      const statusStore = useStatusStore(scopeOfStoreId(this.$id))
      statusStore.reset()

      // Unified session connect: every session has a session_id and
      // a creatures[] roster. For solo sessions tabs[0] is the
      // creature's name; for recipe-built terrariums it's "root" (or
      // creatures[0].name when no root). The WS endpoint
      // ``/ws/sessions/{sid}/creatures/{target}/chat`` works for
      // both — there is no agent-vs-terrarium fork.
      let defaultTab = null
      if (instance.has_root) {
        defaultTab = "root"
      } else if (instance.creatures && instance.creatures.length > 0) {
        const { creatures } = instance
        defaultTab = (creatures.find((c) => c.is_lead) || creatures[0]).name
      } else if (instance.channels && instance.channels.length > 0) {
        defaultTab = `ch:${instance.channels[0].name}`
      } else {
        defaultTab = instance.config_name
      }
      if (defaultTab) this._addTab(defaultTab)
      if (initialTab && initialTab !== defaultTab) {
        this._addTab(initialTab)
        this.activeTab = initialTab
      }
      this._connectTerrarium(this._instanceGraphId, generation)

      // Restore saved tabs/active tab for this instance
      this._restoreTabs(instance)
      // After a type-change re-init, keep the user on the creature
      // they were chatting with (still present in the new graph
      // roster). Make sure the tab exists before we activate it —
      // ``_restoreTabs`` may not include it if the user never
      // explicitly switched tabs in the solo phase.
      if (preservedActiveTab && !preservedActiveTab.startsWith("ch:")) {
        const stillThere = (instance.creatures || []).some((c) => c.name === preservedActiveTab)
        if (stillThere) {
          this._addTab(preservedActiveTab)
          this.activeTab = preservedActiveTab
          this._saveTabs()
        }
      }
      if (!this.activeTab) this.activeTab = this.tabs[0] || null
      // The next start may name another creature first.
      const kept = keptTabs(this._instanceId)
      if (this.activeTab && !kept) this._saveTabs()
      // A team that comes back has the creatures of other machines a moment later.
      const read = preservedActiveTab || kept?.activeTab
      if (read && !isStillThere(instance, read)) this._awaitedTab = read
      this._noteAway(instance)
      this._readFirst(generation)
    },

    /**
     * Show the active tab while its connection is still made. Once that is open the tab is
     * read again: only that read is sure to have all that no frame will bring.
     */
    _readFirst(generation) {
      const tab = this.activeTab
      if (!tab || !this.awaitsFirstConnection) return
      const done = this._loadHistory(tab, generation).catch(() => false)
      this._firstRead = markRaw({ tab, done })
    },

    openTab(tabKey) {
      this._addTab(tabKey)
      this._keepSecondTabApart(tabKey)
      this._awaitedTab = null
      this.activeTab = tabKey
      delete this.unreadCounts[tabKey]
      this._saveTabs()
      this.ensureVisibleHistory(tabKey)
    },

    _addTab(key) {
      if (!this.tabs.includes(key)) {
        this.tabs.push(key)
        // A new tab starts empty and unread: showing it reads its history.
        this._dropHistoryController(key)
        this._setMessages(key, [])
      }
    },

    closeTab(tab) {
      const idx = this.tabs.indexOf(tab)
      if (idx === -1) return
      this._dropHistoryController(tab)
      this._endTabLifetime(tab)
      delete this._queuedFollowUpByTab[tab]
      this.tabs = this.tabs.filter((_, i) => i !== idx)
      if (this.activeTab === tab) {
        this.setActiveTab(this.tabs[Math.min(idx, this.tabs.length - 1)] || null)
      }
      if (this.secondTab === tab) this.secondTab = null
      this._saveTabs()
    },

    setActiveTab(tab) {
      this._keepSecondTabApart(tab)
      this._awaitedTab = null
      this.activeTab = tab
      if (tab) delete this.unreadCounts[tab]
      this._saveTabs()
      this.ensureVisibleHistory(tab)
    },

    /**
     * Interrupt the active tab's agent. Also stops its streaming flag.
     * `sendNow` is the id of a waiting message that goes alone: the others stay
     * queued, and the agent is told what it cut off.
     */
    async interrupt(tab, { sendNow = "" } = {}) {
      if (!this._instanceId) return
      const target = tab || this.activeTab
      if (!target || target.startsWith("ch:")) return
      const generation = this._instanceGeneration

      try {
        const first = this._arrivesFirst(target, sendNow)
        if (first) {
          const taken = (await first) === false
          if (taken || generation !== this._instanceGeneration) return
        }
        // Interrupt the main agent processing only.
        // Background jobs (sub-agents, background tools) are NOT cancelled —
        // they have their own lifecycle and must be stopped individually
        // via stopTask() from the running jobs panel.
        if (this.processingByTab[target]) {
          // Unified routing: every session has a session_id (graph_id)
          // and creatures keyed by name. ``interruptCreature`` works
          // for both solo (1-creature graph) and multi-creature.
          await terrariumAPI.interruptCreature(this._instanceGraphId, target, { sendNow })
          if (generation === this._instanceGeneration) {
            await this._resyncHistory(target, { generation })
            // The frames of this interrupt can outdate the read above.
            if (this._queuedFollowUpByTab[target]?.holding) this._scheduleBranchResync(target)
          }
        }
        // Do NOT mark running parts as interrupted or remove running jobs.
        // The backend will send proper done/error events when jobs complete.
      } catch (err) {
        this._tellFailed("chat.stopFailed", err)
      }
    },

    async loadCommandInventory(tab, { force = false } = {}) {
      if (!tab || tab.type === "channel") return { commands: [], skills: [] }
      const tabKey = tab.key
      const cached = this.commandInventoryByTab[tabKey]
      const fetchedAt = this._commandInventoryFetchedAtByTab[tabKey] || 0
      if (!force && cached && Date.now() - fetchedAt < COMMAND_INVENTORY_TTL_MS) return cached
      if (!force && this._commandInventoryRequestByTab[tabKey]) {
        return this._commandInventoryRequestByTab[tabKey]
      }
      if (force) {
        this._commandInventoryGenerationByTab[tabKey] =
          (this._commandInventoryGenerationByTab[tabKey] || 0) + 1
      }
      const generation = this._commandInventoryGenerationByTab[tabKey] || 0
      const instanceGeneration = this._instanceGeneration
      const sessionId = this._instanceGraphId || this._instanceId
      const creature = tab.creature || tabKey
      const request = terrariumAPI
        .getCreatureCommandInventory(sessionId, creature)
        .then((inventory) => {
          const tabStillOpen = this.tabs.includes(tabKey)
          const sessionStillOpen =
            this._instanceGeneration === instanceGeneration &&
            (this._instanceGraphId || this._instanceId) === sessionId
          if ((this._commandInventoryGenerationByTab[tabKey] || 0) !== generation) {
            const replacement = this._commandInventoryRequestByTab[tabKey]
            if (replacement && replacement !== request) return replacement
            if (sessionStillOpen && tabStillOpen) return this.loadCommandInventory(tab)
            return inventory
          }
          if (!sessionStillOpen || !tabStillOpen) {
            return inventory
          }
          this.commandInventoryByTab[tabKey] = inventory
          this._commandInventoryFetchedAtByTab[tabKey] = Date.now()
          this.commandInventoryRevisionByTab[tabKey] =
            (this.commandInventoryRevisionByTab[tabKey] || 0) + 1
          return inventory
        })
        .finally(() => {
          if (this._commandInventoryRequestByTab[tabKey] === request) {
            delete this._commandInventoryRequestByTab[tabKey]
          }
        })
      this._commandInventoryRequestByTab[tabKey] = request
      return request
    },

    invalidateCommandInventory(tab = null) {
      const invalidate = (tabKey) => {
        this._commandInventoryGenerationByTab[tabKey] =
          (this._commandInventoryGenerationByTab[tabKey] || 0) + 1
        delete this._commandInventoryFetchedAtByTab[tabKey]
        delete this._commandInventoryRequestByTab[tabKey]
      }
      if (tab) {
        invalidate(typeof tab === "string" ? tab : tab.key)
        return
      }
      const tabKeys = new Set([
        ...Object.keys(this.commandInventoryByTab),
        ...Object.keys(this._commandInventoryFetchedAtByTab),
        ...Object.keys(this._commandInventoryGenerationByTab),
        ...Object.keys(this._commandInventoryRequestByTab),
      ])
      for (const tabKey of tabKeys) invalidate(tabKey)
      this._commandInventoryFetchedAtByTab = {}
      this._commandInventoryRequestByTab = {}
    },

    markSlashTarget(tab, entry) {
      if (!tab) return
      const tabKey = typeof tab === "string" ? tab : tab.key
      if (entry) {
        this._slashTargetByTab[tabKey] = {
          type: entry.type || entry.kind,
          name: entry.name,
        }
      } else delete this._slashTargetByTab[tabKey]
    },

    async prepareSlashSend(tab, content) {
      const parsed = _parseSlashCommand(content)
      if (!parsed || !tab || tab.type === "channel") return null
      if (parsed.command === "btw") return { type: "command", name: "btw" }
      const marked = this._slashTargetByTab[tab.key]
      if (marked && marked.name.toLowerCase() === parsed.command) return marked
      const inventory = await this.loadCommandInventory(tab)
      const commands = inventory.commands || []
      const isCommand = commands.some((entry) =>
        [entry.name, ...(entry.aliases || [])].some(
          (name) => name.toLowerCase() === parsed.command,
        ),
      )
      if (isCommand) return { type: "command", name: parsed.command }
      const skill = inventory.skills?.find(
        (entry) => entry.enabled && entry.name.toLowerCase() === parsed.command,
      )
      return skill ? { type: "skill", name: skill.name } : null
    },

    /**
     * Send `text` (a string or content parts) to `tab`, the active conversation by default.
     * In a channel, `replyTo` is the id of the message it answers. `viewing` says to a
     * creature which file is open beside the chat, none of it for none, and what of this
     * window it may show in another way (`window`), `listening` that the user
     * hears the answer. `beside`: it is not the draft of the conversation.
     */
    async send(
      text,
      {
        tab = this.activeTab,
        replyTo = "",
        viewing = null,
        listening = false,
        beside = false,
      } = {},
    ) {
      if (!tab) return
      if (typeof text === "string" ? !text.trim() : !text.length) return

      const slashCommand = _parseSlashCommand(text)
      if (slashCommand && !tab.startsWith("ch:")) {
        const tabInfo = this.tabs[tab]
        const target = this._slashTargetByTab[tab]
        delete this._slashTargetByTab[tab]
        // A host page without a route for the command sends it as text, which runs it too.
        const hasRoute = terrariumAPI.hasCommandRoute?.(slashCommand.command) ?? true
        if (hasRoute && runsAsCommand(slashCommand, target)) {
          const result = await terrariumAPI.executeCreatureCommand(
            this._instanceGraphId || this._instanceId,
            tabInfo?.creature || tab,
            slashCommand.command,
            slashCommand.args,
            slashCommand.command === "btw"
              ? ""
              : `/${slashCommand.command} ${slashCommand.args}`.trim(),
          )
          this.invalidateCommandInventory(tab)
          return { handled: "command", result }
        }
      }
      const connected = this._ws?.readyState === WebSocket.OPEN
      const away = !!this.awayByTab[tab] || this._isOffSocket(tab)
      const linked = connected && !serverSilent.value
      const waits = !linked && !this.awaitsFirstConnection && this.keepsTrying()
      const held = !linked && !away && !this.machineMissing && (waits || this.awaitsFirstConnection)
      if (!tab.startsWith("ch:") && !linked && !held && !away && !this.machineMissing) {
        throw Error("Chat is not connected")
      }

      if ((linked || held) && !away && !slashCommand && this._answerByTyping(tab, text))
        return { handled: "answer" }

      const now = Date.now()
      const contentParts = typeof text === "string" ? [{ type: "text", text }] : text
      const place = placeIn(this, tab, beside)
      if (tab.startsWith("ch:")) {
        // The channel's own broadcast shows the message; no local row is added.
        const said = [contentParts, replyTo]
        const id = idFor(place, said, channelMessageId)
        const post = () =>
          terrariumAPI.sendToChannel(
            this._instanceGraphId,
            tab.slice(3),
            contentParts,
            "human",
            replyTo || null,
            id,
          )
        noteDelivery(await sendUnder(id, place, said, post))
        return
      }
      // Client-minted stable id so a message that gets buffered mid-turn
      // can be edited / cancelled by id (UXI-08a). The backend echoes it
      // as the pending id; the ``input_queued`` ack confirms the slot.
      const mint = () => `c_${now}_${Math.random().toString(36).slice(2, 8)}`
      const eventId = idFor(place, contentParts, mint)
      if (this._isShown(tab, eventId)) {
        // Sent again after a missing answer, and there already.
        forgetUnsure(place)
        return
      }
      const msg = { ...inputRow(contentParts, eventId, now), _inputEchoPending: true }
      const target = tab
      const payload = { type: "input", target, content: contentParts, event_id: eventId }
      const branchView = this.branchViewByTab[tab]
      if (this._browsedBranchByTab[tab] && branchView && Object.keys(branchView).length)
        payload.branch_view = { ...branchView }
      if (viewing) payload.viewing = viewing
      if (listening) payload.listening = true
      // Which side of KT it came from, for its record.
      payload.by = useShellKind().byFinger.value ? "phone" : "page"
      // The server answers a command that has no route of its own from here.
      if (slashCommand) payload.language = useLocaleStore().locale
      if ((!linked && !held) || away) {
        const post = () => this._sendWithoutChat(tab, msg, payload)
        return sendUnder(eventId, place, contentParts, post)
      }
      // From here on `_unanswered` sends it again.
      forgetUnsure(place)

      if (waits || this.processingByTab[tab]) {
        if (waits) msg.awaitsLink = true
        // Don't put in main chat — hold in this tab's queue, shown
        // above the input box. The queue is per-tab so a busy stream
        // on tab A never surfaces a "queued" banner on tab B (Bug 3).
        msg.queued = true
        msg.queuedTab = tab
        if (!this.queuedMessagesByTab[tab]) this.queuedMessagesByTab[tab] = []
        this.queuedMessagesByTab[tab].push(msg)
      } else {
        if (!slashCommand) msg._onItsWay = true
        this._addMsg(tab, msg)
      }

      this._sendInput(tab, payload)
      _rememberSentInput(this, eventId)
      this._capturePendingBranchPath(target, payload.branch_view)
      if (waits) return
      // Flip processing optimistically — the backend's
      // processing_start event will confirm it; this ensures the
      // indicator and interrupt button appear immediately on the
      // correct tab even before the first chunk arrives.
      this._expectWork(target)
    },

    /** Take typed words as the answer to the one question `tab` stands still for; false without one. */
    _answerByTyping(tab, content) {
      if (tab.startsWith("ch:") || this._browsedBranchByTab[tab]) return false
      const parts = typeof content === "string" ? [{ type: "text", text: content }] : content
      if (parts.some((part) => part.type !== "text")) return false
      const question = answeredByTyping(withQuestionsBeside(this, tab))
      const text = parts.map((part) => part.text).join("\n")
      return !!question && this.submitUIReply(tab, question.eventId, "submit", { text })
    },

    /** Whether the conversation or its queue has the message `eventId`. */
    _isShown(tab, eventId) {
      const rows = [...(this.queuedMessagesByTab[tab] || []), ...(this.messagesByTab[tab] || [])]
      return rows.some((row) => row.eventId === eventId)
    },

    /** What a row holds of a message with this content. */
    _contentFields: (content) => normalizeMessageContent(content),

    /** The queue row of a message that waits and that this page did not send. */
    _waitingRow(tab, waiting) {
      const row = inputRow(waiting.content, waiting.event_id, waiting.typed_at * 1000)
      return { ...row, id: "u_" + waiting.event_id, queued: true, queuedTab: tab }
    },

    _removeUnacceptedInput(tab, eventId) {
      if (!eventId) return false
      const queue = this.queuedMessagesByTab[tab] || []
      const optimistic = (row) => row.eventId === eventId && row._inputEchoPending
      const index = queue.findIndex(optimistic)
      if (index >= 0) {
        queue.splice(index, 1)
        return false
      }
      const rows = this.messagesByTab[tab] || []
      const rowIndex = rows.findIndex(optimistic)
      if (rowIndex < 0) return false
      rows.splice(rowIndex, 1)
      return true
    },

    async _loadHistory(target, generation = this._instanceGeneration) {
      return this._resyncHistory(target, { generation, suppressErrors: true, initialLoad: true })
    },

    async ensureVisibleHistory(tab) {
      if (
        !tab ||
        this.tabsLeft.includes(tab) ||
        !this.tabs.includes(tab) ||
        !this._instanceGraphId ||
        !this._instanceId
      )
        return false
      if (this.wsStatus !== "open" || !this._historyLoaded) return false
      const controller = _historyPageMap(this).get(tab)
      if (controller?.kind === "saved" || controller?.getState().pending) return false
      const page = this.historyPageByTab[tab]
      if (page?.initialized && !page.stale) return true
      if (this.branchOperationByTab[tab] || this._branchResyncPendingByTab[tab]?.active)
        return false
      if (this._heldFramesByTab[tab]) return false
      const generation = this._instanceGeneration
      const held = markRaw([])
      this._heldFramesByTab[tab] = held
      if (page?.loadFailed)
        this.historyPageByTab[tab] = { ...page, loadFailed: false, loadError: "" }
      try {
        for (let attempt = 0; attempt < 3; attempt += 1) {
          const stood = this._standOf(tab)
          if (await this._resyncHistory(tab, { generation, initialLoad: true })) {
            this._sendAnswersAgain()
            return true
          }
          if (generation !== this._instanceGeneration) return false
          // Only a change made here during the read is worth another read.
          if (isUpToDate(null, stood, this._standOf(tab))) return false
        }
        return false
      } catch (err) {
        console.error("Visible tab history load failed:", err)
        if (generation === this._instanceGeneration)
          this.historyPageByTab[tab] = {
            ...this.historyPageByTab[tab],
            loadFailed: true,
            loadError: apiErrorDetail(err),
          }
        return false
      } finally {
        if (this._heldFramesByTab[tab] === held) {
          delete this._heldFramesByTab[tab]
          for (const data of held) this._onMessage(data)
        }
      }
    },

    /** Connect single WS for terrarium.
     *
     * Phase 3 collapsed the legacy ``/ws/terrariums/{id}`` route into
     * the per-creature ``/ws/sessions/{sid}/creatures/{cid}/chat`` URL.
     * The frontend wires onto the terrarium's root creature; per-tab
     * channel views read history through the legacy
     * ``terrariumAPI.getHistory`` path until the multi-tab session
     * shell is ported (Stage 3 work).
     */
    _connectTerrarium(terrariumId, generation, { allTabs = false } = {}) {
      // Bind the WS to whichever tab was added first — the backend
      // routes per-message ``target`` so any sub-tab can drive its
      // own creature over this connection.
      const target =
        this.tabs.find((tab) => !tab.startsWith("ch:") && !this.tabsLeft.includes(tab)) ||
        Object.keys(this.creatureIdsByTab).find((tab) => !this.tabsLeft.includes(tab)) ||
        "root"
      this._socketTab = target
      this._openWs({
        generation,
        path: `/ws/sessions/${encodeURIComponent(terrariumId)}/creatures/${encodeURIComponent(target)}/chat?groups=1`,
        onOpen: () => {
          const socket = this._ws
          // Load history for the *active* tab first, then the WS-bound tab
          // (tabs[0]) plus every channel tab. After a typeChanged
          // re-init the active tab may not be tabs[0] (we restore
          // the user's pre-upgrade focus), so loading only tabs[0]
          // would leave the active tab empty until the user clicks
          // away and back.
          const loads = []
          const seen = new Set()
          const first = this._firstRead
          this._firstRead = null
          const load = async (tab) => {
            if (first?.tab === tab) await Promise.race([first.done, after(FIRST_READ_MS)])
            return this._loadHistory(tab, generation)
          }
          const enqueue = (tab) => {
            if (!tab || seen.has(tab) || this.tabsLeft.includes(tab)) return
            seen.add(tab)
            loads.push(load(tab))
          }
          if (this.activeTab) enqueue(this.activeTab)
          enqueue(target)
          for (const tab of this.tabs) {
            if (allTabs || tab.startsWith("ch:")) enqueue(tab)
          }
          loads.push(this._readWorkAgain(seen, generation))
          Promise.all(loads)
            .catch((err) => console.error("Terrarium history load failed:", err))
            .finally(() => {
              if (socket === this._ws) this._flushWsBuffer(generation)
            })
        },
        reconnect: () => this._connectTerrarium(terrariumId, generation),
      })
    },

    /** Shared WS bootstrap: wires onmessage/onclose, handles generation
     *  checks, and schedules exponential-backoff reconnects. */
    _openWs({ generation, path, onOpen, reconnect, autoReconnect = this._autoReconnect }) {
      // Always replace the buffer so history events are re-accumulated
      // on reconnect — the backend re-replays state on open.
      this._historyLoaded = false
      this._wsBuffer = []
      this._heldFramesByTab = {}
      this._historyPositionByTab = {}
      this._shownPositionByTab = {}
      this._copyShownByTab = {}
      // The server says it anew, also of what it answered while no socket was open.
      this._workByTab = {}
      // Frames sent while no socket was open are missing from every loaded tab.
      for (const page of Object.values(this.historyPageByTab)) page.stale = true
      this._cancelReconnect()
      let openedAt = 0

      const previousWs = this._ws
      const ws = markRaw(openSocket(path))
      this._ws = ws
      if (previousWs && previousWs !== ws) previousWs.close()
      this.wsStatus = "reconnecting"

      ws.onopen = () => {
        if (generation !== this._instanceGeneration || ws !== this._ws) return
        this.wsStatus = "open"
        this.awaitsFirstConnection = false
        openedAt = Date.now()
        this._noteSocketOpen()
        this._sendClientHello()
        this._sendStatesAgain()
        if (!this._helloWatchStop) {
          this._helloWatchStop = markRaw(watchHelloRenderers(() => this._sendClientHello()))
        }
        onOpen?.()
      }
      ws.onmessage = (event) => {
        if (generation !== this._instanceGeneration || ws !== this._ws) return
        let data
        try {
          data = JSON.parse(event.data)
        } catch (err) {
          console.warn("Failed to parse WS message:", err)
          return
        }
        watching.heard()
        if (data.type !== "frames") return this._takeFrame(data)
        for (const frame of data.frames) {
          try {
            this._takeFrame(frame)
          } catch (err) {
            console.error("A frame could not be shown:", err)
          }
          if (ws !== this._ws) return
        }
      }
      const watching = markRaw(
        watchSocket(ws, {
          busy: () => Object.values(this.processingByTab).some(Boolean),
          lost: (doubted) => {
            if (!autoReconnect || ws !== this._ws) return
            if (doubted) doubtServer({ now: true })
            ws.onclose(doubted ? undefined : { reason: SERVER_ANSWERS })
          },
        }),
      )
      this._socketWatch = watching
      this._silenceWatchStop ??= markRaw(
        watch(serverSilent, (silent) => silent && this._holdUnanswered()),
      )
      let lost = false
      ws.onclose = (event) => {
        watching.stop()
        if (lost || generation !== this._instanceGeneration || ws !== this._ws) return
        lost = true
        this.wsStatus = "reconnecting"
        this._noteClosed(event?.code)
        this._chatHeard = false
        this.modelRecoveryByTab = {}
        this.outageByTab = {}
        this.silenceByTab = {}
        this.outputsWaitingByTab = {}
        // The follow-up marker only describes frames on this connection.
        this._queuedFollowUpByTab = {}
        this.toolArgsProgressByTab = {}
        this.toolDraftByTab = {}
        this._releaseBranchOperations()
        this._keepAnswers()
        if (event?.reason === "node lost") this._notifyWorkerDisconnect()
        if (!autoReconnect) {
          this.wsStatus = "closed"
          closeAllLiveWidgets(this)
          return
        }
        this._comesBack ??= markRaw(comeBack(() => this._openAgain?.(), COME_BACK))
        this._openAgain = () => {
          this._cancelReconnect()
          if (generation !== this._instanceGeneration || ws !== this._ws) return
          if (this._instanceHostId !== useHostsStore().activeHostId) {
            this._ws = null
            this.wsStatus = "closed"
            closeAllLiveWidgets(this)
            return
          }
          reconnect()
        }
        this._comesBack.ended(openedAt)
        this._comesBack.later({ soon: [TEAM_CHANGED, SERVER_ANSWERS].includes(event?.reason) })
        if (this.awayMachine) this._restWhileAway()
        this._machineWatchStop = markRaw(
          watch(
            () => [this.machineMissing, this.awayMachine, this.ownNodeReady],
            ([missing, away, ready]) => {
              if (!missing && ready) this._comesBack?.now()
              else if (away) this._restWhileAway()
            },
          ),
        )
      }
      ws.onerror = () => {
        if (generation !== this._instanceGeneration || ws !== this._ws) return
        // onclose fires after this; reconnect is scheduled there.
        this._releaseBranchOperations()
      }
    },

    /** Take one frame of the open socket: it is shown, or held while the history it follows loads. */
    _takeFrame(data) {
      if (data.type === "pong") return
      this._noteAnswer(data)
      if (data.type !== "error") {
        this._comesBack?.good()
        if (this._machineLeftTold) this._machineLeftTold = false
        if (!this._chatHeard) this._chatHeard = true
      }
      const waiting = this._historyLoaded
        ? this._heldFramesByTab[this._tabForSource(data.source || "")]
        : this._wsBuffer
      if (waiting) waiting.push(data)
      else this._onMessage(data)
    },

    /** Drop a scheduled reconnect and the wait for the machine. */
    _cancelReconnect() {
      this._comesBack?.stop()
      this._machineWatchStop?.()
      this._machineWatchStop = null
    },

    /**
     * Surface a one-shot toast when the WS drops for a worker-hosted
     * session, unless the page already shows its machine as missing.
     * Only fires when the cluster store is in lab-host mode
     * and the home site is not the host itself.  No-op in standalone.
     */
    _notifyWorkerDisconnect() {
      const home = this.sessionInfo?.homeNode || "_host"
      if (home === "_host") return
      const cluster = useClusterStore()
      if (!cluster.isCluster || this._machineLeftTold || this.machineMissing) return
      this._machineLeftTold = true
      cluster.markSiteOffline(home)
      const locale = useLocaleStore()
      const lang = locale.current || "en"
      const notifications = useNotificationsStore()
      notifications.push({
        level: "warn",
        title: translate(lang, "cluster.disconnect.title"),
        body: translate(lang, "cluster.disconnect.body", { site: home }),
        timeoutMs: 8000,
      })
    },

    /** Flush any events that arrived while history was still loading. */
    _flushWsBuffer(generation) {
      if (generation !== this._instanceGeneration) return
      this._historyLoaded = true
      if (this._wsBuffer) {
        const frames = this._wsBuffer
        this._wsBuffer = []
        for (const data of frames) {
          try {
            this._onMessage(data)
          } catch (err) {
            console.error("A frame could not be shown:", err)
          }
        }
      }
      this._askQueueAgain()
      // A message that comes before the answer would leave what was asked to the background.
      this._sendAnswersAgain()
      this._sendUnanswered()
      void this._reviewWaiting()
    },

    /**
     * Reconcile ``runningJobs`` for one tab against a replay's
     * ``pendingJobs`` — the authoritative "still running per canonical
     * history" set for that tab.
     *
     * Additions/merges ALWAYS apply: stamp ``tab``, keep the earliest
     * known ``startedAt`` (a live entry pre-dates any rebuild
     * approximation and must not be pushed forward).
     *
     * Removals apply ONLY when ``fetchedAt`` is given (a history fetch
     * drove this rebuild) and only for tab-owned jobs whose
     * ``startedAt`` pre-dates the fetch: a job that started after the
     * fetch began is newer live state the stale history can't speak to.
     * Pure branch-switch rebuilds pass ``fetchedAt = null`` and never
     * remove.
     */
    _reconcileRunningJobs(tab, pendingJobs, fetchedAt = null, liveJobIds = null) {
      if (this.machineAwayAt(tab)) return
      const liveIds = Array.isArray(liveJobIds) ? new Set(liveJobIds) : null
      const pendingIds = new Set(
        Object.keys(pendingJobs).filter((id) => !liveIds || liveIds.has(id)),
      )
      for (const [jobId, job] of Object.entries(pendingJobs)) {
        if (!pendingIds.has(jobId)) continue
        const existing = this.runningJobs[jobId]
        // Keep the earliest known start — a live entry pre-dates any
        // rebuild approximation and must not be pushed forward.
        let startedAt = job.startedAt
        if (existing?.startedAt && (startedAt == null || existing.startedAt < startedAt)) {
          startedAt = existing.startedAt
        }
        // Merge, not replace: replay carries canonical fields (name,
        // type, startedAt) and wins for those, but UI-only fields set on
        // the live entry (cancelling, …) that the replay never carries
        // must survive. A job never comes back from the background.
        this.runningJobs[jobId] = {
          ...existing,
          ...job,
          promotable: job.promotable !== false && existing?.promotable !== false,
          tab: job.tab || existing?.tab || tab || undefined,
          startedAt,
        }
      }
      for (const jobId of liveIds || []) {
        if (!this.runningJobs[jobId]) {
          this.runningJobs[jobId] = {
            name: jobId,
            tab,
            startedAt: fetchedAt ?? Date.now(),
            promotable: false,
          }
        }
      }
      if (fetchedAt != null) {
        for (const [jobId, job] of Object.entries(this.runningJobs)) {
          if (job.tab !== tab) continue
          if ((liveIds || pendingIds).has(jobId)) continue
          if (job.startedAt == null || job.startedAt >= fetchedAt) continue
          delete this.runningJobs[jobId]
        }
      }
      if (pendingIds.size > 0 || liveIds?.size > 0) this._ensureJobTimer()
      this._checkJobTimer()
    },

    /** Take in that the creature of `tab` works on `jobs` (`{id: {name, type,
     *  startedAt, promotable}}`), and whether it is in a turn, for a tab nothing was heard
     *  of since the chat opened. */
    noteWork(tab, jobs, inTurn = true) {
      if (tab in this.processingByTab || this.machineAwayAt(tab)) return
      this._seeWork(tab, inTurn)
      this._reconcileRunningJobs(tab, jobs)
    },

    /** Restore running jobs from replay result. A fetch-driven load
     *  passes ``fetchedAt`` so stale tab-owned jobs the fresh history no
     *  longer lists are pruned (reconnect after a missed terminal). */
    _restoreRunningState(tabKey, pendingJobs, isProcessing = false, fetchedAt = null) {
      this._reconcileRunningJobs(tabKey, pendingJobs, fetchedAt)
      if (tabKey) {
        this.processingByTab[tabKey] = !!isProcessing
        this._rehydrateRunningParts(tabKey, pendingJobs)
      }
    },

    _rehydrateRunningParts(tabKey, pendingJobs) {
      const msgs = this.messagesByTab[tabKey]
      if (!msgs) return
      const pendingIds = new Set(Object.keys(pendingJobs))
      for (const msg of msgs) {
        for (const part of msg.parts || []) {
          if (part.type !== "tool") continue
          const partJobId = part.jobId || part.id
          if (!pendingIds.has(partJobId)) continue
          part.status = "running"
          if (!part.startedAt) part.startedAt = pendingJobs[partJobId]?.startedAt || Date.now()
        }
      }
    },

    /** Restore token usage from event log (for page refresh). Totals of a
     *  source that already holds backend-reported usage are left alone —
     *  a history window is only a fallback for viewers without a backend
     *  baseline (saved sessions, older servers); sub-agent snapshots are
     *  always folded in. */
    _restoreTokenUsage(source, events, alreadyDeduped = false) {
      const backendOwned = !!this.tokenUsage[source]?.backend
      // Rebuilt from zero so a reconnect replay does not count rows twice.
      if (!backendOwned) {
        this.tokenUsage[source] = { prompt: 0, completion: 0, total: 0, cached: 0, lastPrompt: 0 }
      }
      const normalizedEvents = alreadyDeduped ? events : _dedupeAdjacentDuplicateEvents(events)
      for (const evt of normalizedEvents) {
        const isTokenEvt =
          (evt.type === "activity" && evt.activity_type === "token_usage") ||
          evt.type === "token_usage"
        // What writing a summary took says nothing about the context.
        const isCompactEvt = evt.type === "compact_complete" || evt.type === "compact_skipped"
        if ((isTokenEvt || isCompactEvt) && !backendOwned) {
          const prev = this.tokenUsage[source]
          this.tokenUsage[source] = {
            prompt: prev.prompt + (evt.prompt_tokens || 0),
            completion: prev.completion + (evt.completion_tokens || 0),
            total: prev.total + (evt.total_tokens || 0),
            cached: prev.cached + (evt.cached_tokens || 0),
            lastPrompt:
              (isTokenEvt && (evt.context_tokens || evt.prompt_tokens)) || prev.lastPrompt,
            cost: sumCosts([prev.cost, costIn(evt, evt.total_tokens)]),
          }
        }
        // Sub-agent cumulative snapshots persist as ``subagent_token_usage``
        // (running updates) and ``subagent_result`` (final); fold the
        // highest per job back into the session total (UXI-03).
        if (evt.type === "subagent_token_usage" || evt.type === "subagent_result") {
          this._recordSubagentUsage(source, evt.job_id, evt)
        }
      }
    },

    /** Replace ``tab``'s usage with backend-reported running totals
     *  (``{prompt, completion, cached, total}``) and context fill. */
    _applyCreatureUsage(tab, usage, contextTokens) {
      if (!tab || !usage || typeof usage !== "object") return
      const prompt = Number(usage.prompt) || 0
      const completion = Number(usage.completion) || 0
      this.tokenUsage[tab] = {
        prompt,
        completion,
        cached: Number(usage.cached) || 0,
        total: Number(usage.total) || prompt + completion,
        lastPrompt: Number(contextTokens) || 0,
        cost: costIn(usage, prompt + completion),
        backend: true,
      }
    },

    /** Adopt each creature's ``token_usage`` / ``context_tokens`` from an
     *  instance snapshot. Totals only grow, so a snapshot older than the
     *  live frames already applied (smaller total) is skipped. */
    _adoptCreatureUsage(instance) {
      for (const c of instance?.creatures || []) {
        if (!c?.name || !c.token_usage || typeof c.token_usage !== "object") continue
        const key = this._rootSourceName && c.name === this._rootSourceName ? "root" : c.name
        const current = this.tokenUsage[key]
        const incoming = Number(c.token_usage.total) || 0
        if (current?.backend && incoming < (current.total || 0)) continue
        this._applyCreatureUsage(key, c.token_usage, c.context_tokens)
      }
    },

    /** Record the latest cumulative token snapshot for a sub-agent job.
     *  Snapshots are cumulative per job (never deltas); keep the
     *  highest-total one so an out-of-order or older frame can't shrink
     *  the running total (UXI-03). */
    _recordSubagentUsage(source, jobId, data) {
      if (!jobId || data?.total_tokens == null) return
      // Key by source+job so two creatures in one terrarium-scoped store
      // with colliding job_ids don't max-overwrite each other (UXI-03).
      const key = `${source || ""}:${jobId}`
      const total = Number(data.total_tokens) || 0
      const prev = this.subagentUsageByJob[key]
      if (prev && total < (prev.total || 0)) return
      this.subagentUsageByJob[key] = {
        prompt: Number(data.prompt_tokens) || 0,
        completion: Number(data.completion_tokens) || 0,
        cached: Number(data.cached_tokens) || 0,
        total,
        cost: costIn(data, total),
      }
    },

    /** Whether a text frame leaves ``source``'s attention state exactly as it is. */
    _textFrameLeavesAttention(source, data) {
      const state = this.attentionByTab[source]
      if (!state) return false
      if (data.replay || data.history || state.background) return true
      return !Object.values(this.runningJobs).some((job) => job.tab === source)
    },

    /** Fold one frame into ``source``'s attention state and publish it. */
    _reduceAttentionFrame(scope, source, data) {
      const { state } = reduceAttentionEdge(
        this.attentionByTab[source] || createAttentionState(),
        data,
        {
          scope,
          tab: source,
          summary: _attentionEdgeSummary(data, this._attentionStreamTextByTab[source]),
        },
      )
      if (!data.replay && !data.history) {
        const hasJobs = Object.values(this.runningJobs).some((job) => job.tab === source)
        if (hasJobs) state.background = true
        else if (
          data.type === "activity" &&
          ["tool_done", "tool_error", "subagent_done", "subagent_error"].includes(
            data.activity_type,
          )
        )
          state.background = false
      }
      this.attentionByTab[source] = state
      publishAttention(scope, source, state, data)
    },

    /** Whether the history shown in ``source`` already holds what ``data`` adds. */
    _isFrameOnScreen(source, data) {
      const covered = source ? this._historyPositionByTab[source] : null
      return (
        typeof covered === "number" &&
        typeof data.log_position === "number" &&
        data.log_position <= covered &&
        _isLoggedFrame(data)
      )
    },

    /** Note a change of `tab` that no numbered frame brought: a history asked for before it is out of date. */
    _changedHere(tab) {
      if (this._tabOfNumberedFrame === tab) return
      this._historyMutationSeqByTab[tab] = (this._historyMutationSeqByTab[tab] || 0) + 1
    },

    /** Where `tab` stands now, to be compared with where it stood when a history was asked for. */
    _standOf(tab) {
      return {
        changes: this._historyMutationSeqByTab[tab] || 0,
        position: this._shownPositionByTab[tab],
      }
    },

    /**
     * Show a frame of the creature. One with a place in the log makes a history out of
     * date that does not reach to it; any other counts as a change made here.
     */
    _onMessage(data) {
      const tab = this._tabForSource(data.source || "")
      if (!tab || typeof data.log_position !== "number") return this._showFrame(data)
      const outer = this._tabOfNumberedFrame
      this._shownPositionByTab[tab] = data.log_position
      this._tabOfNumberedFrame = tab
      try {
        this._showFrame(data)
      } finally {
        this._tabOfNumberedFrame = outer
      }
    },

    _showFrame(data) {
      const source = this._tabForSource(data.source || "")
      const onScreen = this._isFrameOnScreen(source, data)
      if (data.type === "workspace_moved") {
        if (source && typeof data.event_id === "number" && typeof data.notice === "string") {
          const message = _workspaceMoveMessage(data.notice, data.event_id)
          if (!this.messagesByTab[source]?.some((row) => row.id === message.id)) {
            this._closeStreamingAssistant(source)
            this._addMsg(source, message)
          }
        }
        return
      }
      if (data.type === "attached") {
        // The connection opened before the server followed the creatures.
        for (const tab of Object.keys(this.historyPageByTab)) this._readAgain(tab)
        return
      }
      if (source) this._updateToolDraft(source, data)
      if (source) this._updateModelRecovery(source, data)
      if (data.type === "model_recovery") return
      if (data.type === "work") {
        if (source) this._handleWork(source, data)
        return
      }
      if (data.type === "service_outage") {
        if (source) this._updateOutage(source, data.outage)
        return
      }
      if (data.type === "service_silence") {
        if (source) this.silenceByTab[source] = data.silence || []
        return
      }
      if (data.type === "output_waits") {
        if (source) this.outputsWaitingByTab[source] = data.outputs || []
        return
      }
      if (data.type === "tool_args_progress") {
        if (source) this._updateToolArgsProgress(source, data)
        return
      }
      if (source && this.toolArgsProgressByTab[source] && endsToolArgsProgress(data)) {
        delete this.toolArgsProgressByTab[source]
      }
      const runningKey =
        source && data.type === "activity" ? this._trackRunningJob(source, data) : null
      if (source) {
        this._changedHere(source)
        const scope = scopeOfStoreId(this.$id) || "default"
        // Accumulate the turn's raw stream text before any branch-view
        // gating drops frames from the displayed message list. Bounded by
        // the accumulator ceiling — no full-response second copy is kept.
        // Another turn or branch may leave other notes in memory.
        if (data.type === "processing_start" || data.type === "processing_end") {
          this.memoryRevision += 1
        }
        if (data.type === "processing_start") {
          this._attentionStreamTextByTab[source] = ""
        } else if (data.type === "text" && typeof data.content === "string") {
          this._attentionStreamTextByTab[source] = _accumulateAttentionStreamText(
            this._attentionStreamTextByTab[source],
            data.content,
          )
        }
        if (!(data.type === "text" && this._textFrameLeavesAttention(source, data))) {
          this._reduceAttentionFrame(scope, source, data)
        }
      }

      if (data.type === "user_input") {
        this._handleUserInput(source, data)
      } else if (data.type === "text") {
        // If we get text chunks but the tab isn't marked processing
        // (e.g. reconnect mid-stream), flip it so the UI shows the
        // streaming indicator on the correct tab.
        if (source && !this.processingByTab[source]) this._seeWork(source, true)
        // Branch isolation — only mutate ``messagesByTab`` when this
        // chunk belongs to the branch the user is currently viewing.
        // Off-branch chunks (e.g. user clicked <1/2> to see the old
        // branch while branch 2 is still streaming) are dropped from
        // the live mutation path; SessionOutput already persists them
        // and a switch back to the streaming branch will resync.
        if (!onScreen && this._frameMatchesViewedBranch(source, data)) {
          this._appendStreamChunk(source, data.content)
        }
      } else if (data.type === "processing_start") {
        if (source) {
          if (!this._takeWork(source, data)) this.processingByTab[source] = true
          delete this.stoppedByTab[source]
          delete this._queuedFollowUpByTab[source]
        }
        // Update the streaming-branch target whenever the backend
        // tells us which (turn, branch) it just started on. The
        // optimistic prediction we made in regenerate/editMessage
        // gets corrected here if the real branch differs.
        if (source && typeof data.turn_index === "number" && typeof data.branch_id === "number") {
          this._reconcileBranchOperation(
            source,
            data.turn_index,
            data.branch_id,
            data.request_id ?? data.requestId ?? null,
          )
          if (Array.isArray(data.parent_branch_path)) this._goesOnAt(source, data)
        }
        // Promote queued user messages (agent is now processing them), except
        // those that go on waiting behind one that was sent alone.
        const behind = new Set((this.waitingByTab[source] || []).map((item) => item.id))
        this._promoteQueuedMessages(source, (msg) => behind.has(msg.eventId))
      } else if (data.type === "processing_end") {
        if (!onScreen && !data.replay && !data.history)
          this.noteGuestWords(source, this._attentionStreamTextByTab[source])
        if (source) this.branchOperationByTab[source] = null
        // A confirmed queued follow-up starts its own turn right after this
        // frame, unless the server says that none comes; hold ``processingByTab`` true (and history snapshots
        // paused) until that turn's processing_start or a release below.
        const followUp = source ? this._queuedFollowUpByTab[source] : null
        const told = source && this._takeWork(source, data)
        if (followUp && told && !this.processingByTab[source])
          delete this._queuedFollowUpByTab[source]
        else if (followUp) followUp.holding = true
        this._finishStream(source, { keepProcessing: told || Boolean(followUp) })
        if (told && this.processingByTab[source]) this._publishWorkSnapshot(source)
        this._scheduleBranchResync(source)
      } else if (data.type === "idle") {
        const told = source && this._takeWork(source, data)
        if (source) this.branchOperationByTab[source] = null
        this._finishStream(source, { keepProcessing: told })
        this._finishQueuedFollowUpHold(source)
        this._scheduleBranchResync(source)
      } else if (data.type === "activity") {
        this._handleActivity(source, data, runningKey, onScreen)
      } else if (data.type === "image") {
        if (!onScreen) this._handleAssistantImage(source, data)
      } else if (data.type === "channel_message") {
        this._handleChannelMessage(data)
      } else if (
        data.type === "ask_text" ||
        data.type === "confirm" ||
        data.type === "selection" ||
        data.type === "card" ||
        data.type === "notification" ||
        data.type === "progress"
      ) {
        this._handleUIEvent(source, data)
      } else if (data.type === "ui_supersede") {
        this._handleUISupersede(source, data)
      } else if (data.type === "ui_reply_ack") {
        this._handleUIReplyAck(source, data)
      } else if (data.type === "widget") {
        this._handleWidget(source, data)
      } else if (data.type === "widget_close") {
        this._handleWidgetClose(source, data)
      } else if (data.type === "widget_state") {
        this._handleWidgetState(source, data)
      } else if (data.type === "inline_ui_state") {
        this._handleInlineUiState(source, data)
      } else if (data.type === "pearl_version") {
        this._handlePearlVersion(source, data)
      } else if (data.type === "widget_ack") {
        this._handleWidgetAck(source, data)
      } else if (data.type === "input_waits") {
        noteDelivery({ held_for: [data.machine] })
      } else if (data.type === "input_queued") {
        if (source) this._takeWork(source, data)
        this._handlePendingAck(source, data, "queued")
      } else if (data.type === "input_edit_ack") {
        this._handlePendingAck(source, data, "edit")
      } else if (data.type === "input_cancel_ack") {
        if (data.status === "cancelled") this._dropQueuedFollowUpInput(source, data.event_id)
        this._handlePendingAck(source, data, "cancel")
      } else if (data.type === "error") {
        if (data.code === "pwd_change_pending" && data.status === 409) {
          if (this._instanceRuntimeScope === getRuntimeScope()) {
            ElMessage.warning(translate(useLocaleStore().current || "en", PROJECT_MOVE_HINT))
            void useConversationsStore().fetchAll({ force: true })
          }
        } else {
          this._addMsg(source, {
            id: "err_" + Date.now(),
            role: "error",
            content: data.content || "Unknown error",
            timestamp: new Date().toISOString(),
          })
        }
        if (source) {
          this._seeWork(source, false)
          delete this._queuedFollowUpByTab[source]
          if (this.branchOperationByTab[source])
            this._failBranchOperation(source, data.content || "Branch operation failed")
          delete this._pendingBranchPathByTab[source]
        }
      }
    },

    /**
     * Phase B: handle a typed OutputEvent from the bus.
     *
     * For ``progress`` events with ``update_target`` we mutate the
     * existing message in place; for everything else we append a new
     * ``role: "ui_event"`` message. Notifications can either inline
     * (chat surface) or pop as ElMessage toasts (toast surface).
     */
    _handleUIEvent(source, data) {
      const tab = source || ""
      const eventType = data.type
      const eventId = data.event_id || `ev_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
      const payload = data.payload || {}

      // Toast notifications skip the chat list — fire ElMessage and
      // return. Inline notifications fall through to the message path.
      if (eventType === "notification" && data.surface === "toast") {
        const level = payload.level || "info"
        const elType = ["info", "success", "warning", "error"].includes(level) ? level : "info"
        ElMessage({
          type: elType,
          message: payload.text || "",
          duration: payload.duration_ms || 4000,
        })
        return
      }

      // Progress events with update_target mutate the existing one.
      if (eventType === "progress" && data.update_target) {
        const list = this.messagesByTab[tab] || []
        const existing = list.find((m) => m.role === "ui_event" && m.eventId === data.update_target)
        if (existing) {
          existing.payload = { ...existing.payload, ...payload }
          this._changedHere(tab)
          return
        }
        // Fall through — first emit was missed; treat as new.
      }

      const msg = {
        id: `ui_${eventId}`,
        role: "ui_event",
        uiEventType: eventType,
        eventId,
        payload,
        interactive: !!data.interactive,
        surface: data.surface || "chat",
        tab,
        timestamp: new Date().toISOString(),
        replied: false,
        superseded: false,
        timedOut: false,
        cancelled: false,
        repliedActionId: "",
        repliedValues: null,
      }
      this._addMsg(tab, msg)
    },

    _handleUISupersede(source, data) {
      const tab = source || ""
      const list = this.messagesByTab[tab] || []
      const target = list.find((m) => m.role === "ui_event" && m.eventId === data.event_id)
      if (target && !target.replied) {
        target.superseded = true
      }
    },

    _handleUIReplyAck(source, data) {
      const tab = source || ""
      const list = this.messagesByTab[tab] || []
      const target = list.find((m) => m.role === "ui_event" && m.eventId === data.event_id)
      this._noteAnswerAck(data.event_id, data.status)
      if (target) _answerAcked(target, data.event_id, data.status)
    },

    _findWidgetMessage(tab, eventId) {
      const drawn = (m) => (m.role === "widget" || m.role === "ui_event") && m.eventId === eventId
      return withQuestionsBeside(this, tab).find(drawn) || null
    },

    /** A ``widget`` frame: a new widget, or a patch when it has ``update_target``. */
    _handleWidget(source, data) {
      const tab = source || ""
      this._addWidgetRow(tab, source, data)
      if (data.update_target || !data.event_id || !data.payload?.renderer) return
      const opened = _genericWidgetMessage(tab, data.event_id, {
        ...data.payload,
        interactive: !!data.interactive,
        surface: data.surface || "chat",
      })
      openLiveWidget(this, tab, data, widgetFromMessage(opened))
    },

    _addWidgetRow(tab, source, data) {
      const payload = data.payload || {}
      if (data.update_target) {
        const existing = this._findWidgetMessage(tab, data.update_target)
        if (existing) {
          _applyWidgetPatch(existing, payload)
          if (payload.state) this._forgetOwnWidgetState(tab, data.update_target)
          return
        }
        if (!payload.renderer) return
      }
      const eventId = data.update_target || data.event_id
      if (!eventId) return
      const known = this._findWidgetMessage(tab, eventId)
      if (known) return askAgain(known, payload.spec)
      const kind = legacyKindOf(payload.renderer)
      if (kind) {
        if (kind === "notification" && data.surface === "toast") {
          this._handleUIEvent(source, {
            type: kind,
            event_id: eventId,
            surface: "toast",
            payload: payload.spec || {},
          })
          return
        }
        this._addMsg(
          tab,
          _legacyWidgetMessage(tab, eventId, kind, payload.spec || {}, {
            interactive: !!data.interactive,
            surface: data.surface || "chat",
            timestamp: new Date().toISOString(),
          }),
        )
        return
      }
      const message = _genericWidgetMessage(tab, eventId, {
        ...payload,
        interactive: !!data.interactive,
        surface: data.surface || "chat",
      })
      this._addMsg(tab, message)
    },

    _handleWidgetClose(source, data) {
      const target = this._findWidgetMessage(source || "", data.event_id)
      const close = data.payload || data
      if (target) {
        _closeWidgetMessage(target, close)
        const held = this._answers?.get(data.event_id)
        if (held?.held && !isOpenQuestion(target)) this._closeAnswer(data.event_id, held, target)
      }
      if (close.input_id) {
        this._settle(close.input_id)
        this._dropQueued(source || "", close.input_id)
      }
      closeLiveWidget(this, data)
    },

    /** Whether any of ``ids`` is an input this store sent since it was created. */
    ownsInput(ids) {
      if (!Array.isArray(ids) || !this._sentInputIds) return false
      return ids.some((id) => this._sentInputIds.has(id))
    },

    /** The creature a chat tab talks to: the ``root`` alias names the privileged creature. */
    creatureForTab(tab) {
      return tab === "root" && this._rootSourceName ? this._rootSourceName : tab
    },

    _handleWidgetState(source, data) {
      const target = this._findWidgetMessage(source || "", data.event_id)
      if (target?.role === "ui_event") patchQuestion(target, data)
      else if (target?.role === "widget" && data.state && typeof data.state === "object") {
        target.state = { ...data.state }
        this._forgetOwnWidgetState(source || "", data.event_id)
        this._keepOwnWidgetStates(source || "")
      }
    },

    /** ``widget_ack``: legacy kinds map like ``ui_reply_ack``; generic widgets keep the last ack. */
    _handleWidgetAck(source, data) {
      ackLiveWidget(this, data)
      if (data.status === "accepted" && data.kind === "state")
        return void this._ownWidgetStates?.confirmed(data.confirm)
      if (data.kind === "inline_ui_state") {
        if (data.status === "accepted") return void this._ownInlineUiStates?.confirmed(data.confirm)
        this._ownInlineUiStates?.settle(source || "", data.event_id)
        return
      }
      const target = this._findWidgetMessage(source || "", data.event_id)
      if (!target) return
      const kind = data.kind || "message"
      if (kind === "message") this._noteAnswerAck(data.event_id, data.status)
      if (target.role === "widget") {
        target.lastAck = { kind, status: data.status || "" }
        if (kind === "state") this._forgetOwnWidgetState(source || "", data.event_id)
        return
      }
      if (kind !== "message") return
      switch (data.status) {
        case "accepted":
        case "superseded":
        case "unknown":
          _answerAcked(target, data.event_id, data.status)
          break
        case "dropped":
        case "rate_limited":
          target.replied = false
          target.repliedActionId = ""
          target.repliedValues = null
          break
      }
    },

    /** Send a frame of a widget; false when it cannot reach its creature. */
    _sendWidgetFrame(frame) {
      if (frame.target && this.machineAwayAt(frame.target)) return false
      if (!this._ws || this._ws.readyState !== WebSocket.OPEN) return false
      try {
        this._ws.send(JSON.stringify({ ...frame, ts: Date.now() / 1000 }))
        return true
      } catch (err) {
        console.error(`${frame.type} failed:`, err)
        return false
      }
    },

    /** Send one widget message (``widget_msg``) for the widget ``eventId`` in ``tab``. */
    submitWidgetMessage(tab, eventId, name, data = {}, origin = "renderer") {
      return this._sendWidgetFrame({
        type: "widget_msg",
        target: tab,
        event_id: eventId,
        name,
        data: data || {},
        origin: origin === "app" ? "app" : "renderer",
      })
    },

    /** Announce this client's widget renderers on the current socket. */
    _sendClientHello() {
      ensureBuiltinWidgetRenderers()
      return this._sendWidgetFrame({
        type: "client_hello",
        protocol: 1,
        renderers: helloRenderers(),
      })
    },

    /** Take over the backend's list of events that wait for ``source``. */
    _applyWaiting(source, waiting) {
      if (!source) return
      const list = Array.isArray(waiting) ? waiting : []
      this.waitingByTab[source] = list
      const queue = this.queuedMessagesByTab[source] || []
      const rows = this.messagesByTab[source] || []
      for (const row of queue) {
        if (row.waitsFor && list.some((item) => item.id === row.eventId)) delete row.waitsFor
      }
      const said = (id) => !!id && rows.some((row) => row.eventId === id)
      const synced = syncQueuedMessages(queue, list, said)
      if (synced.length !== queue.length || synced.some((row, i) => row !== queue[i])) {
        this.queuedMessagesByTab[source] = synced
      }
    },

    /** Note that `job` waits for the job `id`, or for nothing without one. */
    _setWait(job, id, tool = "", about = "", window = "") {
      const name = this.runningJobs[id]?.name || tool || id
      job.waitingFor = id ? { id, name, about, window } : null
      job.waitChangedAt = Date.now()
    },

    /** Take what the server says is open (`questions` of a first page); without it nothing changes. */
    _adoptQuestions(tab, questions) {
      if (!Array.isArray(questions)) return
      this.questionsBesideByTab[tab] = openBeside(
        this.messagesByTab[tab] || [],
        questions,
        ({ id, type, payload }) => ({
          ..._legacyWidgetMessage(tab, id, type, payload, {
            interactive: true,
            timestamp: new Date((payload.asked_at || 0) * 1000).toISOString(),
          }),
        }),
      )
      this.attentionByTab[tab] = adoptQuestions(
        this.attentionByTab[tab] || createAttentionState(),
        questions,
      )
    },

    /** Take the waits (`{job: {id, tool, about}}`) of a history read at `fetchedAt`; what the stream said since is newer. */
    _restoreWaits(tab, waits, fetchedAt) {
      for (const [id, job] of Object.entries(this.runningJobs)) {
        if (job.tab !== tab || job.waitChangedAt >= fetchedAt) continue
        const holder = waits?.[id]
        if (holder?.id !== job.waitingFor?.id)
          this._setWait(job, holder?.id, holder?.tool, holder?.about)
      }
    },

    _trackRunningJob(source, data) {
      if (data.replay || data.history) return null
      const at = data.activity_type
      if (at === "tool_start" || at === "subagent_start") {
        let key = data.job_id || data.id || "tc_" + Date.now()
        if (!data.job_id && !data.id) {
          while (this.runningJobs[key]) key += "_"
        }
        this.runningJobs[key] = {
          name: data.name || "unknown",
          type: at === "subagent_start" ? "subagent" : "tool",
          startedAt: this.runningJobs[key]?.startedAt ?? Date.now(),
          promotable: !data.background,
          tab: source,
        }
        this._ensureJobTimer()
        this._changedHere(source)
        return key
      }
      if (at === "tool_waiting") {
        const job = this.runningJobs[data.job_id]
        if (job?.tab === source) {
          const { waiting_for: id, waiting_for_tool: tool, waiting_for_about: about } = data
          this._setWait(job, id, tool, about, data.waiting_for_window)
        }
        return data.job_id || ""
      }
      if (at === "tool_window") {
        const job = this.runningJobs[data.job_id]
        if (job?.tab === source)
          job.worksIn = { title: data.works_in, users: !!data.works_in_users }
        return data.job_id || ""
      }
      if (
        ["tool_done", "tool_error", "subagent_done", "subagent_error", "task_promoted"].includes(at)
      ) {
        const key =
          data.job_id ||
          (this.runningJobs[data.id]?.tab === source ? data.id : null) ||
          Object.entries(this.runningJobs)
            .reverse()
            .find(
              ([, job]) =>
                job.tab === source &&
                job.name === (data.name || "unknown") &&
                job.type === (at.startsWith("subagent_") ? "subagent" : "tool"),
            )?.[0]
        const job = this.runningJobs[key]
        if (job?.tab === source) {
          if (at === "task_promoted") job.promotable = false
          else delete this.runningJobs[key]
        }
        this._checkJobTimer()
        this._changedHere(source)
        return key || ""
      }
      return null
    },

    _handleActivity(
      source,
      data,
      runningKey = this._trackRunningJob(source, data),
      onScreen = false,
    ) {
      const at = data.activity_type
      const name = data.name || "unknown"

      // Forward ALL activities to the per-attach status store. We
      // can't rely on inject here (actions run detached from setup),
      // so recover scope from this store's $id and pass it through.
      const statusStore = useStatusStore(scopeOfStoreId(this.$id))
      statusStore.handleActivity(data)

      if (
        (at === "compact_complete" || at === "context_cleared") &&
        typeof data.context_tokens === "number" &&
        this.tokenUsage[source]
      ) {
        this.tokenUsage[source] = { ...this.tokenUsage[source], lastPrompt: data.context_tokens }
      }

      if (at === "processing_complete") this._noteAnswers(source, data.answered)

      if (at === "works_at") {
        const who = creatureNameFor(source, this._rootSourceName)
        useInstancesStore().placeTold(this._instanceGraphId, who, data.works_at)
        return
      }

      if (at === "memory_changed") {
        this.memoryRevision += 1
        return
      }

      if (at === "assistant_reasoning") {
        const tab = source || data.agent_name || this.activeTab
        if (onScreen || !this._frameMatchesViewedBranch(tab, data)) return
        const list = this.messagesByTab[tab] || []
        const target = [...list].reverse().find((message) => message?.role === "assistant")
        if (target) {
          _insertReasoningSegments(
            target,
            data._kt_assistant_segments || [],
            `live_${data.id || "reasoning"}_r`,
          )
          target._pendingReasoningCursor = undefined
        }
        return
      }

      if (at === "event_queue") {
        this._applyWaiting(source, data.waiting)
        return
      }

      if (at === "session_info") {
        if (Array.isArray(data.waiting)) this._applyWaiting(source, data.waiting)
        if (source) this._greetWork(source, data)
        if ("outage" in data) this._updateOutage(source, data.outage)
        if (Array.isArray(data.silence)) this.silenceByTab[source] = data.silence
        if (Array.isArray(data.output_waits)) this.outputsWaitingByTab[source] = data.output_waits
        if (Object.prototype.hasOwnProperty.call(data, "model_recovery")) {
          if (data.model_recovery) {
            this._updateModelRecovery(source, { ...data.model_recovery, type: "model_recovery" })
          } else if (
            !this.modelRecoveryByTab[source] ||
            data.ts >= this.modelRecoveryByTab[source].request_started_at
          ) {
            delete this.modelRecoveryByTab[source]
          }
        }
        // Session id is global regardless of which creature emitted.
        if (data.session_id) this.sessionInfo.sessionId = data.session_id
        // Model fields are PER CREATURE — key them by the emitting
        // source. Writing them straight into the global object let
        // whichever creature spoke last stomp the model shown for
        // every tab.
        const info = {}
        if (data.model) info.model = data.model
        if (data.llm_name) info.llmName = data.llm_name
        if (data.config_name) info.configName = data.config_name
        if (data.config_ref) info.configRef = data.config_ref
        if (data.max_context != null) info.maxContext = data.max_context
        if (data.context_window !== undefined) info.contextWindow = data.context_window
        if (data.compact_threshold != null) info.compactThreshold = data.compact_threshold
        if (data.max_context != null) info.contextLimit = data.context_limit || data.max_context
        if (data.context_length !== undefined) info.contextLength = data.context_length
        if (data.given) info.given = data.given
        const tab = source || data.agent_name || ""
        if (tab && data.branch_view) this._adoptAuthoritativeBranchView(tab, data.branch_view)
        if (tab && data.token_usage)
          this._applyCreatureUsage(tab, data.token_usage, data.context_tokens)
        if (tab && Object.keys(info).length) {
          const isRoot = tab === this._rootSourceName && this.tabs.includes("root")
          for (const key of isRoot ? [tab, "root"] : [tab]) {
            const known = this.modelByTab[key]
            const unnamed = _losesModelName(known, data) ? { llmName: "" } : {}
            this.modelByTab[key] = { ...known, ...unnamed, ...info }
          }
        }
        // Capability flags ride the same frame (older servers omit them,
        // which keeps the previous per-tab value intact).
        if (tab && data.capabilities) {
          this.capabilitiesByTab[tab] = data.capabilities
          if (tab === this._rootSourceName && this.tabs.includes("root")) {
            this.capabilitiesByTab["root"] = data.capabilities
          }
        }
        // The global sessionInfo keeps tracking the PRIMARY (bound)
        // creature only — it is the fallback for tabs with no entry.
        const isPrimary =
          !tab || tab === this.tabs[0] || (this.tabs[0] === "root" && tab === this._rootSourceName)
        if (isPrimary) {
          if (_losesModelName(this.sessionInfo, data)) this.sessionInfo.llmName = ""
          if (data.model) this.sessionInfo.model = data.model
          if (data.llm_name) this.sessionInfo.llmName = data.llm_name
          if (data.agent_name) this.sessionInfo.agentName = data.agent_name
          if (data.config_name) this.sessionInfo.configName = data.config_name
          if (data.config_ref) this.sessionInfo.configRef = data.config_ref
          if (data.max_context != null) {
            this.sessionInfo.maxContext = data.max_context
            this.sessionInfo.contextLimit = data.context_limit || data.max_context
          }
          if (data.context_window !== undefined)
            this.sessionInfo.contextWindow = data.context_window
          if (data.compact_threshold != null)
            this.sessionInfo.compactThreshold = data.compact_threshold
        }
        return
      }

      if (at === "token_usage") {
        if (data.totals) {
          this._applyCreatureUsage(source, data.totals, data.context_tokens ?? data.prompt_tokens)
        } else {
          // Servers without running totals: add deltas; a source with no
          // history baseline yet stays partial so its history load rebuilds it.
          const prev = this.tokenUsage[source] || {
            prompt: 0,
            completion: 0,
            total: 0,
            cached: 0,
            lastPrompt: 0,
            partial: true,
          }
          this.tokenUsage[source] = {
            ...(prev.partial ? { partial: true } : {}),
            prompt: prev.prompt + (data.prompt_tokens || 0),
            completion: prev.completion + (data.completion_tokens || 0),
            total: prev.total + (data.total_tokens || 0),
            cached: prev.cached + (data.cached_tokens || 0),
            lastPrompt: data.prompt_tokens || prev.lastPrompt,
            cost: sumCosts([prev.cost, costIn(data, data.total_tokens)]),
          }
        }
        if (onScreen) return
        const list = this.messagesByTab[source] || []
        const target = [...list].reverse().find((message) => message?.role === "assistant")
        if (target?.parts) target._pendingReasoningCursor = target.parts.length
        return
      }

      if (at === "user_input_injected") {
        // Feat 3 — backend just folded a buffered user_input into
        // the current turn. Clear the matching queued banner and
        // surface the message in the chat as a normal user bubble.
        // Branch-isolation: only relevant for the viewed branch.
        if (this._frameMatchesViewedBranch(source, data)) {
          this._handleUserInputInjected(source, data)
        }
        return
      }

      if (at === "interrupt") {
        if (source) this.stoppedByTab[source] = true
        // The agent's controller was cancelled mid-turn (user clicked
        // interrupt, or the backend's flush-after-interrupt promoted
        // buffered events into fresh turns). The FE's queue MUST clear
        // here — otherwise the queued banner sticks forever because the
        // expected ``user_input_injected`` activity never fires for the
        // cancelled turn. Promotes the queue into chat history so the
        // user still sees what they typed; the next turn (started by
        // the agent's flush-after-interrupt) will pick those messages
        // up as fresh inputs.
        const queued = source ? this.queuedMessagesByTab[source] || [] : []
        const alone = data.goes_alone || ""
        const confirmed = queued
          .filter((msg) => msg.backendQueued && !msg.unsent && (!alone || msg.eventId === alone))
          .map((msg) => msg.eventId)
        if (source && confirmed.length) {
          this._queuedFollowUpByTab[source] = { ids: confirmed, holding: false }
        }
        const rows = this.messagesByTab[source]
        if (data.stopped_by && rows && !onScreen && this._frameMatchesViewedBranch(source, data))
          rows.push({ id: "stop_" + Date.now(), role: "stopped", timestamp: "" })
        this._promoteQueuedMessages(source, (msg) => !!alone && msg.eventId !== alone)
        return
      }

      if (!this.messagesByTab[source] || onScreen) return
      // Branch isolation — every remaining activity below mutates the
      // displayed message list. If this frame is for a branch the user
      // isn't currently viewing (e.g. branch 2 is streaming while the
      // user clicked back to branch 1), DROP the mutation; the event is
      // still persisted server-side and the next resync picks it up
      // when the user switches back. Frames without branch metadata
      // pass through (legacy / non-per-turn activity).
      if (!this._frameMatchesViewedBranch(source, data)) return
      const msgs = this.messagesByTab[source]
      // Every remaining activity mutates live chat state. Bump the
      // mutation generation so an in-flight /history fetch that was
      // snapshotted before this frame cannot clobber the fresher live
      // state when it resolves (e.g. a tool_done landing during the
      // fetch must not be reverted to "running" by the stale replay).
      if (runningKey === null) {
        this._changedHere(source)
      }

      // A notice stands between two rounds: the text after it is a new reply.
      if (["wire_inbound", "background_result", "trigger_fired", "page_message"].includes(at)) {
        this._closeStreamingAssistant(source)
      }

      if (at === "wire_inbound") {
        // Output-wiring delivery from another creature. The fields
        // arrive at the top level of the WS frame (filtered through
        // ``_STREAM_METADATA_KEYS`` on the backend) — not under a
        // nested ``metadata`` object. That's also the shape the
        // history replay produces, so reading from ``data.*``
        // directly keeps live + reload paths consistent.
        msgs.push({
          id: `wire_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
          role: "wire_inbound",
          from: data.from || data.detail || "",
          to: data.to || source,
          preview: data.content_preview || "",
          withContent: data.with_content !== false,
          // The sender's turn travels under its own key; the frame's
          // plain turn_index/branch_id are receiver-timeline stamps.
          turnIndex: data.source_turn_index || 0,
          // Cross-site delivery flag — set by the backend forwarder
          // (terrarium_output_wire.py) for cross-node wires.
          crossNode: !!(data.cross_node || data.metadata?.cross_node),
          timestamp: new Date().toISOString(),
        })
        return
      }

      if (at === "compact_start") {
        const round = data.compact_round || data.round || 0
        const existing = rowFor(msgs, round, "running")
        if (existing) {
          existing.summary = ""
          existing.status = "running"
          existing.messagesCompacted = 0
          Object.assign(existing, whyOf(data))
        } else {
          msgs.push({
            id: "compact_" + round + "_" + Date.now(),
            role: "compact",
            round,
            summary: "",
            status: "running",
            messagesCompacted: 0,
            ...whyOf(data),
            began: data.ts,
            timestamp: new Date().toISOString(),
          })
        }
        return
      }

      if (at === "background_result") {
        msgs.push({
          id: "bgres_" + Date.now(),
          role: "bg_result",
          ...backgroundResultFields(data),
          timestamp: new Date().toISOString(),
        })
        return
      }

      if (at === "compact_skipped" || at === "compact_complete")
        this._applyCreatureUsage(source, data.totals, data.context_tokens)

      if (at === "compact_skipped") {
        const round = data.compact_round || data.round || 0
        const existing = runningRow(msgs, round)
        if (existing) {
          existing.status = "skipped"
          Object.assign(existing, { reason: data.reason || "", ...writerOf(data), ...whyOf(data) })
        }
        return
      }

      if (at === "compact_complete") {
        const round = data.compact_round || data.round || 0
        const fields = {
          round,
          ...readSummary(data),
          ...writerOf(data),
          ...whyOf(data),
          status: "done",
          messagesCompacted: data.messages_compacted || 0,
        }
        const existing = rowFor(msgs, round, "done")
        if (existing) {
          Object.assign(existing, fields)
          return
        }
        msgs.push({
          id: "compact_" + round + "_" + Date.now(),
          role: "compact",
          ...fields,
          began: data.ts,
          timestamp: new Date().toISOString(),
        })
        return
      }

      if (at === "command_result" || at === "command_error") {
        this._showTypedCommandAnswer(source, data)
        return
      }

      if (at === "screen_kept") {
        const call = this._findToolPart(source, msgs, "", data.job_id)
        if (call) call.screen = data.screen
        return
      }

      if (at === "context_cleared") {
        msgs.push({
          id: "clear_" + Date.now(),
          role: "clear",
          messagesCleared: data.messages_cleared || 0,
          began: data.ts,
          timestamp: new Date().toISOString(),
        })
        return
      }

      if (at === "processing_error") {
        const errorType = data.error_type || "Error"
        const errorMsg = data.error || data.detail || "Unknown error"
        msgs.push({
          id: "err_" + Date.now(),
          role: "error",
          errorType,
          ..._stopFields(data),
          content: errorMsg,
          isResponse: _errorOwnsResponse(msgs, msgs.length, data.turn_index, data.branch_id),
          timestamp: new Date().toISOString(),
          ...(typeof data.turn_index === "number" ? { turnIndex: data.turn_index } : {}),
          ...(typeof data.branch_id === "number" ? { branchId: data.branch_id } : {}),
        })
        if (source) this._seeWork(source, false)
        return
      }

      if (at === "file_note" && data.note?.kind === "away") {
        const lang = useLocaleStore().current || "en"
        const title = awayText((key, params) => translate(lang, key, params), data.note)
        useNotificationsStore().push({ level: "info", title, timeoutMs: 8000 })
        this._resyncHistory(source)
        return
      }
      if (at === "session_saved") {
        this.unsavedByTab[source] = false
        this._setMessages(source, [...msgs])
        return
      }

      if (at === "file_note") {
        if (data.note?.kind === "not_saved") this.unsavedByTab[source] = true
        msgs.push({ id: "note_" + Date.now(), role: "file_note", note: data.note, timestamp: "" })
        return
      }

      if (at === "drive_turn") {
        msgs.push(_driveTurnMessage(data, "drv_" + Date.now(), new Date().toISOString()))
        return
      }

      if (at === "page_message") {
        msgs.push(_pageMessage(data, "page_" + Date.now(), new Date().toISOString()))
        return
      }

      if (at === "trigger_fired") {
        msgs.push(_triggerMessage(data, "trig_" + Date.now(), new Date().toISOString()))
        return
      }

      if (at === "tool_start" || at === "subagent_start") {
        if (source && !this.processingByTab[source]) this._seeWork(source, true)
        const last = this._ensureAssistantMsg(msgs)
        this._commitPendingReasoningRound(last)
        if (last.parts.length > 0) {
          const tail = last.parts[last.parts.length - 1]
          if (tail.type === "text") tail._streaming = false
        }
        const toolId = data.id || runningKey || "tc_" + Date.now()
        const jobId = data.job_id || ""
        const startedPart = {
          type: "tool",
          id: toolId,
          jobId,
          name,
          kind: at === "subagent_start" ? "subagent" : "tool",
          args: markRaw(data.args || (data.task ? { task: data.task } : { info: data.detail })),
          status: "running",
          result: "",
          tools_used: data.tools_used || [],
          children: [],
          startedAt: Date.now(),
          llm_name: at === "subagent_start" ? data.llm_name || "" : "",
          model: at === "subagent_start" ? data.model || "" : "",
        }
        last.parts.push(startedPart)
        this._indexToolPart(source, startedPart, msgs)
      } else if (at === "tool_done" || at === "subagent_done") {
        let tc = this._findToolPart(source, msgs, name, data.job_id)
        if (!tc) {
          const last = this._ensureAssistantMsg(msgs)
          tc = {
            type: "tool",
            id: data.id || "tc_" + Date.now(),
            jobId: data.job_id || "",
            name,
            kind: at === "subagent_done" ? "subagent" : "tool",
            args: {},
            status: "done",
            result: "",
            tools_used: [],
            children: [],
          }
          last.parts.push(tc)
          this._indexToolPart(source, tc, msgs)
        }
        tc.status = "done"
        if (at === "subagent_done") {
          tc.llm_name = data.llm_name || tc.llm_name || ""
          tc.model = data.model || tc.model || ""
        }
        const payload = toolResultPayload(data.result || (data.output ?? data.detail) || "", data)
        tc.result = payload.result
        tc.resultParts = payload.resultParts
        tc.resultMeta = payload.resultMeta
        tc.cut = payload.cut
        if (data.tools_used) tc.tools_used = data.tools_used
        if (data.turns != null) tc.turns = data.turns
        if (data.duration != null) tc.duration = data.duration
        if (data.total_tokens != null) tc.total_tokens = data.total_tokens
        if (data.prompt_tokens != null) tc.prompt_tokens = data.prompt_tokens
        if (data.completion_tokens != null) tc.completion_tokens = data.completion_tokens
        if (data.cached_tokens != null) tc.cached_tokens = data.cached_tokens
        if (at === "subagent_done") this._recordSubagentUsage(source, data.job_id, data)
      } else if (at === "tool_error" || at === "subagent_error") {
        let tc = this._findToolPart(source, msgs, name, data.job_id)
        if (!tc) {
          const last = this._ensureAssistantMsg(msgs)
          tc = {
            type: "tool",
            id: data.id || "tc_" + Date.now(),
            jobId: data.job_id || "",
            name,
            kind: at === "subagent_error" ? "subagent" : "tool",
            args: {},
            status: "error",
            result: "",
            tools_used: [],
            children: [],
          }
          last.parts.push(tc)
          this._indexToolPart(source, tc, msgs)
        }
        tc.status = data.interrupted || data.final_state === "interrupted" ? "interrupted" : "error"
        if (data.final_state === "cancelled") tc.stopped = true
        if (data.final_state === "not_started") tc.notStarted = true
        if (at === "subagent_error") {
          tc.llm_name = data.llm_name || tc.llm_name || ""
          tc.model = data.model || tc.model || ""
        }
        const payload = toolResultPayload(
          resultWithError(data.result || data.output, data) || data.detail || "",
          data,
        )
        tc.result = payload.result
        tc.resultParts = payload.resultParts
        tc.resultMeta = payload.resultMeta
        tc.cut = payload.cut
        if (data.tools_used) tc.tools_used = data.tools_used
        if (data.turns != null) tc.turns = data.turns
        if (data.duration != null) tc.duration = data.duration
        if (data.total_tokens != null) tc.total_tokens = data.total_tokens
        if (data.prompt_tokens != null) tc.prompt_tokens = data.prompt_tokens
        if (data.completion_tokens != null) tc.completion_tokens = data.completion_tokens
        if (data.cached_tokens != null) tc.cached_tokens = data.cached_tokens
        if (at === "subagent_error") this._recordSubagentUsage(source, data.job_id, data)
      } else if (at === "subagent_token_update") {
        // Live token usage update from a running sub-agent
        const saName = data.subagent || ""
        const saJobId = data.job_id || ""
        this._recordSubagentUsage(source, saJobId, data)
        const sa = this._findSubagentPart(source, msgs, saName, saJobId, !!saJobId)
        if (sa) {
          if (data.total_tokens) sa.total_tokens = data.total_tokens
          if (data.prompt_tokens) sa.prompt_tokens = data.prompt_tokens
          if (data.completion_tokens) sa.completion_tokens = data.completion_tokens
          if (data.cached_tokens) sa.cached_tokens = data.cached_tokens
        }
      } else if (at?.startsWith("subagent_tool_")) {
        // Sub-agent internal tool activity: find parent by job_id or name
        const saName = data.subagent || ""
        const saJobId = data.job_id || ""
        const sa = this._findSubagentPart(source, msgs, saName, saJobId)
        if (sa) {
          if (!sa.children) sa.children = []
          if (!sa.tools_used) sa.tools_used = []
          const toolName = data.tool || data.detail || ""
          const subAct = at.replace("subagent_", "")
          if (subAct === "tool_start" && toolName) {
            sa.children.push({
              type: "tool",
              name: toolName,
              kind: "tool",
              args: { info: data.detail || "" },
              status: "running",
              result: "",
              call: data.call || "",
              toolCallId: data.tool_call_id || "",
            })
            if (!sa.tools_used.includes(toolName)) sa.tools_used.push(toolName)
          } else if (["tool_done", "tool_error"].includes(subAct) && toolName) {
            const child = _openCallOf(sa, toolName, data, (c) => c.status === "running")
            if (child) {
              child.status = subAct === "tool_done" ? "done" : "error"
              child.result = data.detail || ""
              if (data.change) child.resultMeta = { ...child.resultMeta, ..._madeBy(data) }
            }
          }
        }
      }
    },

    /** Stop a running job; throws when the server did not take it. */
    async stopTask(jobId) {
      const target = this.runningJobs[jobId]?.tab || this.activeTab
      const { terrariumAPI } = await import("@/platform/api/api")
      await terrariumAPI.stopCreatureTask(this._instanceGraphId, target, jobId)
      if (this.runningJobs[jobId]) this.runningJobs[jobId].cancelling = true
    },

    /** Tell the user that what they pressed was refused; `key` names the words, with {error}. */
    _tellFailed(key, err) {
      ElMessage.error(
        translate(useLocaleStore().current || "en", key, { error: apiErrorDetail(err) }),
      )
    },

    /** Promote a running direct task to background via API. */
    async promoteTask(jobId) {
      if (!this._instanceId) return
      if (this.runningJobs[jobId]) {
        this.runningJobs[jobId].promotable = false
      }
      try {
        const target = this.runningJobs[jobId]?.tab || this.activeTab
        if (!target || target.startsWith("ch:")) return
        const { terrariumAPI } = await import("@/platform/api/api")
        await terrariumAPI.promoteCreatureTask(this._instanceGraphId, target, jobId)
      } catch (err) {
        if (this.runningJobs[jobId]) this.runningJobs[jobId].promotable = true
        this._tellFailed("chat.promoteFailed", err)
      }
    },

    /** True when a failed edit/regen request plausibly reached the
     *  backend and may still be executing (these POSTs block through
     *  the whole rerun): a gateway timeout, or no HTTP response with
     *  either a post-dispatch cut (timeout) or a demonstrably
     *  reachable server (chat WS open). Offline/DNS/refused failures
     *  with a dead WS count as never-dispatched. */
    _requestMayStillBeRunning(err) {
      const status = err?.response?.status
      if (status === 502 || status === 504) return true
      if (err?.response != null) return false
      if (typeof err?.mayHaveRun === "boolean") return err.mayHaveRun
      if (err?.code === "ECONNABORTED" || err?.code === "ETIMEDOUT") return true
      return this.wsStatus === "open"
    },

    /** Highest persisted event_id in an event list (optimistic
     *  placeholders excluded); null when none carry one. */
    _maxEventId(events) {
      let max = null
      for (const ev of events || []) {
        if (ev?._optimistic) continue
        const id = ev?.event_id
        if (typeof id === "number" && (max == null || id > max)) max = id
      }
      return max
    },

    /** Highest branch_id recorded for a turn in the cached event log
     *  (1 when the turn exists but never branched; null when the turn
     *  is unknown). */
    _latestBranchForTurn(tab, turnIndex) {
      if (tab == null || turnIndex == null) return null
      let latest = null
      for (const ev of this.eventsByTab[tab] || []) {
        if (ev?.turn_index !== turnIndex) continue
        const b = ev?.branch_id
        if (typeof b === "number" && (latest == null || b > latest)) latest = b
      }
      return latest
    },

    _markBranchResyncPending(tab = this.activeTab, expected = null) {
      if (!tab) return
      const pending = this._branchResyncPendingByTab[tab] || {}
      const next = {
        active: true,
        retries: pending.retries || 0,
        expectedBranchByTurn: {
          ...(pending.expectedBranchByTurn || {}),
          ...(expected?.expectedBranchByTurn || {}),
        },
      }
      if (Object.hasOwn(pending, "baselineMaxEventId")) {
        next.baselineMaxEventId = pending.baselineMaxEventId
        next.baselinePhysicalFingerprint = pending.baselinePhysicalFingerprint
      }
      // Metadata-poor branch ops have no expected branch to verify, so
      // fingerprint the pre-op physical log and require actual advancement.
      if (expected?.baselineFromCache && !Object.hasOwn(next, "baselineMaxEventId")) {
        const physical = (this.eventsByTab[tab] || []).filter((evt) => !evt?._optimistic)
        next.baselineMaxEventId = this._maxEventId(physical)
        next.baselinePhysicalFingerprint = _physicalFingerprint(physical)
      }
      this._branchResyncPendingByTab[tab] = next
    },

    _scheduleBranchResync(tab) {
      if (!tab) return
      // Fire a resync on EVERY processing_end, not only when a branch
      // op is pending. WS-streamed user/assistant messages don't
      // carry turn_index, so without the post-turn resync the
      // messages in ``messagesByTab`` stay turnIndex-less and the
      // retry button can't tell the backend which turn was clicked
      // (it silently falls through to tail-regen — that was the
      // "retry only retries the last message" bug).
      const owner = this._branchRequestIdByTab[tab] ? this._captureBranchOwner(tab) : null
      const isCurrent = () => !owner || this._branchOpOwned(owner)
      if (this._branchResyncTimers[tab]) clearTimeout(this._branchResyncTimers[tab])
      this._branchResyncTimers[tab] = setTimeout(async () => {
        if (!isCurrent()) return
        delete this._branchResyncTimers[tab]
        const pending = this._branchResyncPendingByTab[tab]
        if (pending?.active) {
          pending.retries = (pending.retries || 0) + 1
          if (pending.retries > BRANCH_RESYNC_MAX_RETRIES) {
            this._dropStaleBranchOp(tab, pending)
          }
        }
        try {
          if (owner) await this._resyncHistory(tab, { branchOwner: owner })
          else await this._resyncHistory(tab)
        } catch (e) {
          // Retry only within the branch request that scheduled this read.
          if (isCurrent() && this._branchResyncPendingByTab[tab]?.active) {
            this._scheduleBranchResync(tab)
          }
        }
      }, BRANCH_RESYNC_DELAY_MS)
    },

    _clearBranchResyncTimers() {
      for (const timer of Object.values(this._branchResyncTimers || {})) {
        clearTimeout(timer)
      }
      this._branchResyncTimers = {}
    },

    /** Drop a branch op whose expected branch never landed, INCLUDING
     *  its speculative view state — a dangling ``branchView`` entry
     *  for a nonexistent branch renders blank under strict selection,
     *  and the processing flag would spin forever. */
    _dropStaleBranchOp(tab, pending) {
      for (const [turn, branch] of Object.entries(pending?.expectedBranchByTurn || {})) {
        if (this.branchViewByTab[tab]?.[turn] === branch) {
          const { [turn]: _dropped, ...view } = this.branchViewByTab[tab]
          this.branchViewByTab[tab] = view
        }
        const streaming = this._streamingBranchByTab[tab]
        if (streaming && streaming.turnIndex === Number(turn) && streaming.branchId === branch) {
          delete this._streamingBranchByTab[tab]
        }
      }
      // Purge the synthetic events too — if the follow-up canonical
      // fetch fails there is no later overwrite to retire them.
      const events = this.eventsByTab[tab]
      if (events?.some((ev) => ev?._optimistic)) {
        this._setEvents(
          tab,
          events.filter((ev) => !ev?._optimistic),
        )
      }
      this.processingByTab[tab] = false
      delete this._branchResyncPendingByTab[tab]
      delete this._pendingBranchPathByTab[tab]
      this._rebuildMessages(tab)
    },

    /**
     * Decide whether an incoming WS frame's ``(turn_index, branch_id)``
     * matches the branch the user is currently viewing for that turn.
     *
     * Backend frames now carry ``turn_index`` / ``branch_id``; legacy
     * frames don't. The contract:
     *
     *   - Frame has no ``branch_id`` → trusted (legacy stream, assume
     *     it's for the active branch — most callers have nothing else
     *     to compare against).
     *   - Frame's ``branch_id`` matches the user's branch selection
     *     for that turn (or matches the default-latest when no
     *     explicit selection) → trusted.
     *   - Otherwise → reject, return false. The caller drops the
     *     mutation; the chunk is still persisted server-side and a
     *     branch switch + resync will surface it later.
     */
    /**
     * Map a WS frame's ``source`` (always the creature's REAL name —
     * ``StreamOutput`` is constructed with ``creature.name``) onto the
     * tab key the store actually uses. Recipe-built terrariums key the
     * privileged creature's tab as ``"root"``, so frames tagged with
     * its real name would otherwise miss every ``messagesByTab`` /
     * ``processingByTab`` lookup and be silently dropped — only
     * ``session_info`` had this aliasing before.
     */
    _tabForSource(source) {
      if (
        source &&
        source === this._rootSourceName &&
        !this.messagesByTab[source] &&
        this.messagesByTab["root"]
      ) {
        return "root"
      }
      return source
    },

    _frameMatchesViewedBranch(tab, data) {
      const fb = data?.branch_id
      const ft = data?.turn_index
      if (typeof fb !== "number" || typeof ft !== "number") return true
      const view = this.branchViewByTab[tab]
      const streaming = this._streamingBranchByTab[tab]
      const isStreamed = streaming?.turnIndex === ft && streaming?.branchId === fb
      const fallbackPath =
        data.parent_branch_path ?? (isStreamed ? streaming.parentBranchPath : null)
      if (!_branchMatchesViewedAncestors(this.eventsByTab[tab], view, ft, fb, fallbackPath))
        return false
      if (view && Object.prototype.hasOwnProperty.call(view, ft)) {
        return view[ft] === fb
      }
      // No explicit override — the replay defaults each turn to its
      // latest branch. The streaming target is by construction the
      // latest branch of its turn (the backend opens max+1 before
      // emitting any chunk), so an unset view aligns with "viewing
      // the running branch".
      if (streaming && streaming.turnIndex === ft) {
        return streaming.branchId === fb
      }
      // Fall back to the per-tab branch metadata: latest known branch
      // for this turn IS what the user sees by default.
      const cached = this.eventsByTab[tab]
      if (cached) {
        const latest = _latestRecordedBranch(cached, ft)
        if (latest > 0) return latest === fb
      }
      return true
    },

    _updateModelRecovery(tab, frame) {
      if (!tab) return
      const previous = this.modelRecoveryByTab[tab]
      const next = reduceModelRecovery(previous, frame)
      if (!next || next === previous) return
      this.modelRecoveryByTab[tab] = next
      if (next.phase) {
        this._seeWork(tab, true)
        if (typeof next.turn_index === "number" && typeof next.branch_id === "number") {
          this._promoteStreamingTarget(tab, next.turn_index, next.branch_id)
        }
      }
    },

    _updateOutage(tab, told) {
      if (told) this.outageByTab[tab] = told
      else delete this.outageByTab[tab]
    },

    _updateToolArgsProgress(tab, frame) {
      const chars = Number(frame.chars)
      if (typeof frame.name !== "string" || !frame.name || !Number.isFinite(chars)) return
      this.toolArgsProgressByTab[tab] = {
        name: frame.name,
        chars,
        file: frame.file,
        lines: frame.lines,
        turn_index: frame.turn_index,
        branch_id: frame.branch_id,
      }
    },

    /** ``{name, chars, file, lines}`` of the tool call whose arguments are streaming in ``tab``, or null. */
    toolArgsProgressForTab(tab) {
      const state = this.toolArgsProgressByTab[tab]
      return state && this._frameMatchesViewedBranch(tab, state) ? state : null
    },

    _updateToolDraft(tab, frame) {
      const before = this.toolDraftByTab[tab] || null
      const next = nextToolDraft(before, frame)
      if (next) {
        if (next !== before) this.toolDraftByTab[tab] = next
      } else if (before) delete this.toolDraftByTab[tab]
    },

    /** The draft of the tool call being written in ``tab``, or null. */
    toolDraftForTab(tab) {
      const draft = this.toolDraftByTab[tab]
      return draft && this._frameMatchesViewedBranch(tab, draft) ? draft : null
    },

    dropToolDraft(tab) {
      delete this.toolDraftByTab[tab]
    },

    modelRecoveryForTab(tab) {
      const state = this.modelRecoveryByTab[tab]
      return state?.phase && this._frameMatchesViewedBranch(tab, state) ? state.phase : null
    },

    /**
     * Splice synthetic ``user_input`` + ``user_message`` events for a
     * newly-opened branch into ``eventsByTab[tab]`` so the chevron
     * navigator promotes to ``<N/M>`` the instant Save & Rerun / Retry
     * fires — instead of waiting for the post-turn history resync.
     * The injected events get fenced with negative ``event_id`` so
     * the next real resync recognises them as placeholders and the
     * canonical ones from the backend take over without duplication.
     *
     * Caller is responsible for setting ``branchViewByTab[tab][turnIndex]``
     * to the new branch and calling ``_rebuildMessages`` afterwards.
     * Returns ``true`` when the splice landed, ``false`` if turn /
     * branch metadata were missing (callers can still proceed; the
     * navigator will catch up on resync).
     *
     * ``carriedFrom`` names the branch whose earlier answers and joined
     * messages (the user's and others') the new one keeps. ``writtenBy`` is
     * another person who wrote the message.
     */
    _injectOptimisticBranch(
      tab,
      { turnIndex, branchId, content, requestId, carriedFrom, writtenBy },
    ) {
      if (!tab || typeof turnIndex !== "number" || typeof branchId !== "number") {
        return false
      }
      const events = this.eventsByTab[tab] || []
      // Compute parent_branch_path snapshot from currently-selected
      // branches of prior turns, so the optimistic event's path matches
      // what the backend will write (otherwise the path-aware replay
      // hides this branch when the user has chosen non-latest branches
      // on earlier turns).
      const view = this.branchViewByTab[tab] || {}
      const latestByTurn = new Map()
      for (const evt of events) {
        const ti = evt?.turn_index
        const bi = evt?.branch_id
        if (typeof ti !== "number" || typeof bi !== "number") continue
        const prev = latestByTurn.get(ti) || 0
        if (bi > prev) latestByTurn.set(ti, bi)
      }
      const parentPath = []
      for (const [ti, latest] of latestByTurn) {
        if (ti >= turnIndex) continue
        const chosen = Object.prototype.hasOwnProperty.call(view, ti) ? view[ti] : latest
        parentPath.push([ti, chosen])
      }
      parentPath.sort((a, b) => a[0] - b[0])
      // Negative event ids so the natural-number ones the backend
      // assigns sort after these; the next resync overwrites the cache
      // wholesale, so the negatives are inherently transient.
      const baseId = -Date.now()
      const userInput = {
        type: "user_input",
        content,
        written_by: writtenBy,
        request_id: requestId,
        event_id: baseId,
        turn_index: turnIndex,
        branch_id: branchId,
        parent_branch_path: parentPath,
        _optimistic: true,
      }
      const userMessage = {
        type: "user_message",
        content,
        written_by: writtenBy,
        request_id: requestId,
        event_id: baseId - 1,
        turn_index: turnIndex,
        branch_id: branchId,
        parent_branch_path: parentPath,
        _optimistic: true,
      }
      const carried = carriedEvents(events, turnIndex, carriedFrom).map((evt, index) => ({
        ...evt,
        event_id: baseId - 2 - index,
        branch_id: branchId,
        parent_branch_path: parentPath,
        carried: true,
        _optimistic: true,
      }))
      const processingStart = {
        type: "processing_start",
        event_id: baseId - 2 - carried.length,
        turn_index: turnIndex,
        branch_id: branchId,
        parent_branch_path: parentPath,
        _optimistic: true,
      }
      this._setEvents(tab, [...events, userInput, userMessage, ...carried, processingStart])
      this._changedHere(tab)
      return true
    },

    _branchOperationResult(ok, tab, operation = null, error = null, extra = null) {
      return { ok, tab, operation, error, ...(extra || {}) }
    },

    /** Result for a settle whose view is already dead (superseded by an
     *  instance/tab change or a newer op) — no mutation, no toast. */
    _branchOpSuperseded(tab) {
      return this._branchOperationResult(false, tab, null, null, { superseded: true })
    },

    /** Start a request owner for the selected instance and tab. */
    _branchOpOwner(tab) {
      this._branchRequestIdByTab[tab] = _newRequestId()
      if (this._branchResyncTimers[tab]) clearTimeout(this._branchResyncTimers[tab])
      delete this._branchResyncTimers[tab]
      const pending = this._branchResyncPendingByTab[tab]
      if (pending) this._branchResyncPendingByTab[tab] = { ...pending, retries: 0 }
      return this._captureBranchOwner(tab)
    },

    /** Snapshot branch ownership without starting another request. */
    _captureBranchOwner(tab) {
      return {
        instanceId: this._instanceId,
        graphId: this._instanceGraphId,
        generation: this._instanceGeneration,
        tab,
        requestId: this._branchRequestIdByTab[tab],
      }
    },

    /** True while the captured owner still matches the live store. */
    _branchOpOwned(owner) {
      return (
        this._instanceId === owner.instanceId &&
        this._instanceGraphId === owner.graphId &&
        this._instanceGeneration === owner.generation &&
        this._branchRequestIdByTab[owner.tab] === owner.requestId
      )
    },

    _setBranchOperation(tab, operation) {
      this.branchOperationByTab[tab] = operation
      this.branchOperationErrorByTab[tab] = null
    },

    /** Release in-flight operations when the socket drops: the reconnect banner
     *  reports the drop and the history resync shows how each one ended. */
    _releaseBranchOperations() {
      for (const tab of Object.keys(this.branchOperationByTab)) {
        if (this.branchOperationByTab[tab]) this.branchOperationByTab[tab] = null
      }
    },

    /** The operation of ``tab`` is over when the history has its branch and nothing works. */
    _endBranchOperation(tab, events, payload) {
      const operation = this.branchOperationByTab[tab]
      if (!operation || payload.is_processing !== false) return
      const branch = operation.branchId ?? operation.predictedBranch
      const isIts = (event) =>
        event.turn_index === operation.turnIndex && event.branch_id === branch
      if (events.some(isIts)) this.branchOperationByTab[tab] = null
    },

    _failBranchOperation(tab, error) {
      const message = this._localizedBranchError(error)
      this.branchOperationByTab[tab] = null
      this.branchOperationErrorByTab[tab] = message
      return message
    },

    /** Localized text for a 409 object detail whose ``code`` is a known
     *  "clear the way" conflict code; otherwise ``apiErrorDetail``. */
    _localizedBranchError(error) {
      const detail = error?.response?.data?.detail
      const code = detail && typeof detail === "object" ? detail.code : null
      const text = conflictCodeText(this._currentLocale(), code)
      if (text) return text
      return apiErrorDetail(error, "Branch operation failed")
    },

    _currentLocale() {
      const locale = useLocaleStore()
      return locale.current || "en"
    },

    /** Waiting-feedback phase for a branch operation being submitted:
     *  "stopping" when a turn is streaming, else null (plain starting). */
    _initialBranchPhase(tab) {
      if (tab && this.processingByTab[tab]) return "stopping"
      return null
    },

    _rollbackRegenerateOptimistic(tab, ctx) {
      const {
        optimisticApplied,
        previousEvents,
        previousBranchView,
        previousStreaming,
        previousProcessing,
      } = ctx
      if (optimisticApplied && tab) {
        if (previousEvents == null) delete this.eventsByTab[tab]
        else this._setEvents(tab, previousEvents)
        if (previousBranchView != null) this.branchViewByTab[tab] = previousBranchView
        else delete this.branchViewByTab[tab]
        if (previousStreaming != null) this._streamingBranchByTab[tab] = previousStreaming
        else delete this._streamingBranchByTab[tab]
        this.processingByTab[tab] = previousProcessing
        this._rebuildMessages(tab)
      }
    },

    _reconcileBranchOperation(tab, turnIndex, branchId, requestId = null, prediction = null) {
      if (typeof turnIndex !== "number" || typeof branchId !== "number") return false
      const operation = this.branchOperationByTab[tab]
      if (
        operation?.instanceGeneration != null &&
        operation.instanceGeneration !== this._instanceGeneration
      )
        return false
      if (requestId && requestId !== (operation?.requestId ?? this._branchRequestIdByTab[tab]))
        return false
      const predictedTurn = operation?.turnIndex ?? prediction?.turnIndex
      const predictedBranch = operation?.predictedBranch ?? prediction?.predictedBranch
      if (typeof predictedTurn === "number" && typeof predictedBranch === "number") {
        this._setEvents(
          tab,
          (this.eventsByTab[tab] || []).map((event) => {
            if (
              event?._optimistic &&
              event.turn_index === predictedTurn &&
              event.branch_id === predictedBranch
            ) {
              return { ...event, turn_index: turnIndex, branch_id: branchId }
            }
            return event
          }),
        )
        if (this.branchViewByTab[tab]?.[predictedTurn] === predictedBranch) {
          const nextView = { ...(this.branchViewByTab[tab] || {}) }
          delete nextView[predictedTurn]
          nextView[turnIndex] = branchId
          this.branchViewByTab[tab] = nextView
        }
      }
      const pending = this._branchResyncPendingByTab[tab]
      if (pending?.expectedBranchByTurn && typeof predictedTurn === "number") {
        const expectedBranchByTurn = { ...pending.expectedBranchByTurn }
        delete expectedBranchByTurn[predictedTurn]
        expectedBranchByTurn[turnIndex] = branchId
        this._branchResyncPendingByTab[tab] = { ...pending, expectedBranchByTurn }
      }
      this._promoteStreamingTarget(tab, turnIndex, branchId)
      if (operation)
        this.branchOperationByTab[tab] = { ...operation, phase: "accepted", turnIndex, branchId }
      return true
    },

    /** Snapshot the complete selected path for the first idle-to-processing send. */
    _capturePendingBranchPath(tab, view = null) {
      if (!tab || this.processingByTab[tab]) return
      const events = this.eventsByTab[tab] || []
      const parentPaths = _indexParentPaths(events)
      const knownTurns = new Set(events.map((event) => event.turn_index))
      const project = (selectedView) =>
        _resolveSelectedBranches(
          [
            ...events,
            ...Object.entries(selectedView)
              .filter(([turn]) => !knownTurns.has(Number(turn)))
              .map(([turn, branch]) => ({ turn_index: Number(turn), branch_id: branch })),
          ],
          parentPaths,
          selectedView,
        )
      const selectedView = { ...(view || this.branchViewByTab[tab]) }
      const selected = project(selectedView)
      let anchor = null
      for (const [turn, branch] of [...selected].reverse()) {
        anchor = events.find((event) => event.turn_index === turn && event.branch_id === branch)
        if (anchor) break
      }
      const path = parentPaths.get(anchor?.event_id) || branchPathPairs(anchor?.parent_branch_path)
      const missing = path.filter(([turn]) => !selected.has(turn))
      const whole = missing.length
        ? project({ ...selectedView, ...Object.fromEntries(missing) })
        : selected
      this._pendingBranchPathByTab[tab] = [...whole]
    },

    /** Transfer captured send ancestry onto the live streaming target. */
    _promoteStreamingTarget(tab, turnIndex, branchId) {
      if (!tab || typeof turnIndex !== "number" || typeof branchId !== "number") return
      const streaming = this._streamingBranchByTab[tab]
      const pending = this._pendingBranchPathByTab[tab]
      if (streaming?.turnIndex === turnIndex && streaming?.branchId === branchId) {
        if (!streaming.parentBranchPath && pending) {
          streaming.parentBranchPath = pending.filter(([turn]) => turn > 0 && turn < turnIndex)
        }
      } else {
        const next = { turnIndex, branchId }
        if (pending) {
          next.parentBranchPath = pending.filter(([turn]) => turn > 0 && turn < turnIndex)
        }
        this._streamingBranchByTab[tab] = next
      }
      if (pending) delete this._pendingBranchPathByTab[tab]
    },

    /** A turn begins on the versions that its frame names. */
    _goesOnAt(tab, frame) {
      const { turn_index: turnIndex, branch_id: branchId } = frame
      const parentBranchPath = branchPathPairs(frame.parent_branch_path)
      const served = Object.fromEntries([...parentBranchPath, [turnIndex, branchId]])
      this._servedBranchByTab[tab] = served
      const streaming = this._streamingBranchByTab[tab]
      const isOther = streaming?.turnIndex !== turnIndex || streaming?.branchId !== branchId
      if (this.branchOperationByTab[tab] && isOther) return
      this._streamingBranchByTab[tab] = { turnIndex, branchId, parentBranchPath }
      if (this.branchOperationByTab[tab] || this._browsedBranchByTab[tab]) return
      // Another window or device went on from another version.
      if (!this._frameMatchesViewedBranch(tab, frame)) this._scheduleBranchResync(tab)
    },

    _conversationUserPosition(tab, messageIdx) {
      const msgs = this.messagesByTab[tab] || []
      if (messageIdx == null || messageIdx < 0 || messageIdx >= msgs.length) return null
      if (msgs[messageIdx]?.role !== "user") return null
      let pos = 0
      for (let i = 0; i < messageIdx; i++) {
        if (msgs[i]?.role === "user" && !msgs[i]?.injectedMidTurn) pos += 1
      }
      return pos
    },

    /** Regenerate the last assistant response using current settings.
     *
     * Wipes the entire current assistant turn from the local message
     * list (including tool calls / sub-agent dispatches that were part
     * of it) before triggering regen so the user sees the old turn
     * disappear immediately and the new one stream in fresh as a new
     * branch. After ``processing_end`` arrives via WS, ``_resyncHistory``
     * pulls the canonical event log including branch metadata so the
     * ``<1/N>`` navigator can flip back.
     */
    async regenerateLastResponse({ turnIndex = null, tabId = null } = {}) {
      // ``tabId`` (optional) targets a specific pane's tab; absence keeps
      // the legacy active-tab default. Never re-read activeTab after an await.
      const tab = tabId || this.activeTab
      if (!this._instanceId)
        return this._branchOperationResult(false, tab, null, "No active instance")
      if (this.branchOperationByTab[tab]) {
        return this._branchOperationResult(
          false,
          tab,
          this.branchOperationByTab[tab],
          "A branch operation is already running",
        )
      }
      // Channel-message tabs aren't regen-eligible (the channel isn't a
      // creature with a per-turn LLM response to retry).
      if (!tab || tab.startsWith("ch:")) {
        return this._branchOperationResult(
          false,
          tab,
          null,
          "This tab cannot start a branch operation",
        )
      }
      if (!this.historyEditSupported(tab)) {
        return this._branchOperationResult(
          false,
          tab,
          null,
          "This creature cannot regenerate its conversation history",
        )
      }
      const owner = this._branchOpOwner(tab)
      this._markBranchResyncPending(tab, { baselineFromCache: true })
      const msgs = this.messagesByTab[tab] || []
      // Resolve the target user message + its turn so we can predict
      // the freshly-opened branch and promote the chevron navigator
      // before the backend round-trip completes.
      let targetUserMsg = null
      let resolvedTurnIndex = turnIndex
      if (turnIndex != null) {
        targetUserMsg = msgs.find(
          (m) => m?.role === "user" && !m.injectedMidTurn && m.turnIndex === turnIndex,
        )
      } else {
        for (let i = msgs.length - 1; i >= 0; i--) {
          if (msgs[i]?.role === "user" && !msgs[i].injectedMidTurn) {
            targetUserMsg = msgs[i]
            if (typeof targetUserMsg.turnIndex === "number") {
              resolvedTurnIndex = targetUserMsg.turnIndex
            }
            break
          }
        }
      }
      // Locally splice for instant feedback. With a specific
      // ``turnIndex`` (retry on non-tail), cut from the matching
      // user message onward so the user sees just-the-rerun-target
      // remain. Without a turnIndex (tail regen), drop trailing
      // assistant messages back to the most recent user message.
      let cutAt = msgs.length
      if (turnIndex != null) {
        for (let i = 0; i < msgs.length; i++) {
          if (msgs[i]?.role === "user" && msgs[i]?.turnIndex === turnIndex) {
            cutAt = i + 1
            break
          }
        }
      } else {
        for (let i = msgs.length - 1; i >= 0; i--) {
          if (msgs[i].role === "user") break
          cutAt = i
        }
      }
      if (cutAt < msgs.length) {
        msgs.splice(cutAt)
        this._rebuildMessageIndexes(tab)
      }
      // Snapshot state BEFORE the optimistic mutation so the catch
      // block can roll back cleanly when the API call fails. Without
      // this the tab gets stuck showing KohakUwUing forever (no WS
      // processing_end will fire if the backend never started a turn).
      const previousEvents = this.eventsByTab[tab]
      const previousBranchView =
        tab && this.branchViewByTab[tab] ? { ...this.branchViewByTab[tab] } : null
      const previousStreaming = tab ? this._streamingBranchByTab[tab] : null
      const previousProcessing = !!this.processingByTab[tab]
      // Waiting-phase probe must run BEFORE the optimistic injection sets
      // processing/streaming state (otherwise every regen reads "stopping").
      const initialPhase = this._initialBranchPhase(tab)
      // Optimistic branch promotion: when we know the turn AND its
      // current latest branch, synthesise placeholder events into the
      // event log so the navigator promotes to <N+1/N+1> immediately
      // and the KohakUwUing label binds to the right branch. The next
      // resync replaces these with canonical backend events.
      const knownLatestBranch =
        typeof targetUserMsg?.latestBranch === "number"
          ? targetUserMsg.latestBranch
          : this._latestBranchForTurn(tab, resolvedTurnIndex)
      const predictedBranch = typeof knownLatestBranch === "number" ? knownLatestBranch + 1 : null
      let optimisticApplied = false
      if (typeof resolvedTurnIndex === "number" && predictedBranch != null) {
        const originalContent =
          targetUserMsg?.rawContent ?? targetUserMsg?.contentParts ?? targetUserMsg?.content ?? ""
        const injected = this._injectOptimisticBranch(tab, {
          turnIndex: resolvedTurnIndex,
          branchId: predictedBranch,
          content: originalContent,
          requestId: owner.requestId,
          carriedFrom: targetUserMsg?.locator?.branchId ?? knownLatestBranch,
          writtenBy: targetUserMsg?.writtenBy,
        })
        if (injected) {
          this.branchViewByTab[tab] = _viewUpTo(
            this.branchViewByTab[tab],
            resolvedTurnIndex,
            predictedBranch,
          )
          this._streamingBranchByTab[tab] = {
            turnIndex: resolvedTurnIndex,
            branchId: predictedBranch,
          }
          this._expectWork(tab)
          this._rebuildMessages(tab)
          optimisticApplied = true
          // Arm the stale-history guard with the prediction (same as
          // editMessage).
          this._markBranchResyncPending(tab, {
            expectedBranchByTurn: { [resolvedTurnIndex]: predictedBranch },
          })
        }
      }
      const requestId = owner.requestId
      this._setBranchOperation(tab, {
        type: "regenerate",
        phase: initialPhase || "starting",
        turnIndex: resolvedTurnIndex,
        predictedBranch,
        requestId,
        instanceGeneration: this._instanceGeneration,
      })
      try {
        const { agentAPI } = await import("@/platform/api/api")
        if (!this._branchOpOwned(owner)) return this._branchOpSuperseded(tab)
        // For terrarium: session_id = the terrarium's id, creature_id =
        // the active sub-tab's creature name. For standalone: pass the
        // agent id as both (the API treats ``"_"`` as "any session").
        // Unified routing — every session has a graph_id and creatures
        // keyed by name. Solo sessions just have a 1-creature roster.
        const [sid, cid] = [owner.graphId, tab]
        // Pass the user's ORIGINAL branch view (pre-optimistic) so the
        // backend reloads its in-memory conversation under the subtree
        // the user was actually viewing. The predicted-branch override
        // we set above is only for our own navigator; the backend
        // doesn't know about it yet (it opens that branch itself).
        const branchView = previousBranchView
        let regenResponse
        try {
          regenResponse = await agentAPI.regenerate(sid, cid, {
            turnIndex,
            branchView,
            requestId,
            locator: targetUserMsg?.locator,
            onBusy: "clear",
          })
        } catch (e) {
          // A dead view must not roll back or resync against new state.
          if (!this._branchOpOwned(owner)) {
            return this._branchOpSuperseded(tab)
          }
          // A lost response retains the speculative branch until history confirms it.
          if (optimisticApplied && tab && this._requestMayStillBeRunning(e)) {
            console.warn("Regenerate transport error; keeping optimistic branch:", e)
            this._scheduleBranchResync(tab)
            return this._branchOperationResult(true, tab, this.branchOperationByTab[tab])
          }
          console.warn("Failed to regenerate:", e)
          delete this._branchResyncPendingByTab[tab]
          this._rollbackRegenerateOptimistic(tab, {
            optimisticApplied,
            previousEvents,
            previousBranchView,
            previousStreaming,
            previousProcessing,
          })
          if (e?.superseded) {
            this.branchOperationByTab[tab] = null
            return this._branchOpSuperseded(tab)
          }
          this._scheduleBranchResync(tab)
          const error = this._failBranchOperation(tab, e)
          return this._branchOperationResult(false, tab, null, error)
        }
        if (!this._branchOpOwned(owner)) {
          return this._branchOpSuperseded(tab)
        }
        if (regenResponse?.branch_id != null && regenResponse?.turn_index != null) {
          // Trust the backend's exact branch_id over our prediction —
          // the latest seen by the user might lag the persisted state
          // (e.g. another tab also branched this turn before us). Re-
          // select the navigator and the streaming target to match.
          const realTurn = regenResponse.turn_index
          const realBranch = regenResponse.branch_id
          this._reconcileBranchOperation(tab, realTurn, realBranch, requestId, {
            turnIndex: resolvedTurnIndex,
            predictedBranch,
          })
          this._markBranchResyncPending(tab, {
            expectedBranchByTurn: { [realTurn]: realBranch },
          })
        }
        // The regen is committed server-side from here on — resync
        // failures must not roll it back.
        try {
          await this._resyncHistory(tab, { branchOwner: owner })
        } catch (e) {
          if (!this._branchOpOwned(owner)) return this._branchOpSuperseded(tab)
          this._scheduleBranchResync(tab)
        }
        if (!this._branchOpOwned(owner)) return this._branchOpSuperseded(tab)
        if (regenResponse?.execution_error) {
          this.processingByTab[tab] = false
          this._failBranchOperation(tab, regenResponse.execution_error)
        }
        return this._branchOperationResult(
          true,
          tab,
          this.branchOperationByTab[tab],
          regenResponse?.execution_error || null,
        )
      } catch (e) {
        if (!this._branchOpOwned(owner)) return this._branchOpSuperseded(tab)
        console.warn("Failed to regenerate:", e)
        const error = this._failBranchOperation(tab, e)
        return this._branchOperationResult(false, tab, null, error)
      }
    },

    /** Edit a user message and re-run from that point.
     *
     * Same wipe-and-stream UX as regen: drop everything from the
     * edited message onward, then let the new branch stream in.
     *
     * ``messageIdx`` is the FRONTEND list index (which may include
     * non-conversation rows: errors, triggers, channel posts, splitters,
     * compact bubbles). The backend's ``msg_idx`` counts only
     * conversation messages (user / assistant). We translate here so
     * editing message N in the UI lands on the N-th conversation entry
     * server-side regardless of how many decorations sit in front of it.
     */
    async editMessage(messageIdx, newContent, target = {}) {
      const tab = target.tabId || this.activeTab
      if (!this._instanceId)
        return this._branchOperationResult(false, tab, null, "No active instance")
      if (messageIdx == null)
        return this._branchOperationResult(false, tab, null, "No message selected")
      if (tab?.startsWith("ch:"))
        return this._branchOperationResult(false, tab, null, "Channel messages cannot be edited")
      if (!this.historyEditSupported(tab))
        return this._branchOperationResult(
          false,
          tab,
          null,
          "This creature cannot edit its conversation history",
        )
      if (this.branchOperationByTab[tab]) {
        return this._branchOperationResult(
          false,
          tab,
          this.branchOperationByTab[tab],
          "A branch operation is already running",
        )
      }
      let backendIdx = messageIdx
      let userPosition = target.userPosition
      const locator = target.locator ?? this.messagesByTab[tab]?.[messageIdx]?.locator
      const turnIndex = locator?.turnIndex ?? target.turnIndex
      // Never-branched messages carry no ``latestBranch`` metadata —
      // derive the current max from the cached event log so the
      // prediction (and the stale-history guard) still arm.
      const expectedLatestBranch = target.latestBranch ?? this._latestBranchForTurn(tab, turnIndex)
      this._markBranchResyncPending(tab, {
        expectedBranchByTurn:
          turnIndex != null && expectedLatestBranch != null
            ? { [turnIndex]: expectedLatestBranch + 1 }
            : {},
        baselineFromCache: turnIndex == null || expectedLatestBranch == null,
      })
      let validTarget = false
      if (tab) {
        const msgs = this.messagesByTab[tab] || []
        if (messageIdx >= 0 && messageIdx < msgs.length && msgs[messageIdx]?.role === "user") {
          validTarget = true
          userPosition = userPosition ?? this._conversationUserPosition(tab, messageIdx)
          // Back-compat fallback for servers that only understand the
          // URL index: count rendered conversation rows, excluding
          // decorations. New servers prefer turnIndex/userPosition.
          backendIdx = 0
          for (let i = 0; i < messageIdx; i++) {
            const r = msgs[i]?.role
            if (r === "user" || r === "assistant") backendIdx += 1
          }
        }
      }
      if (!validTarget && turnIndex == null && userPosition == null) {
        delete this._branchResyncPendingByTab[tab]
        return this._branchOperationResult(false, tab, null, "The message has no editable turn")
      }
      const owner = this._branchOpOwner(tab)
      const previousMessages = tab ? [...(this.messagesByTab[tab] || [])] : null
      const previousEvents = tab ? this.eventsByTab[tab] : null
      const previousBranchView =
        tab && this.branchViewByTab[tab] ? { ...this.branchViewByTab[tab] } : null
      const previousStreaming = tab ? this._streamingBranchByTab[tab] : null
      const previousProcessing = tab ? !!this.processingByTab[tab] : false
      // Waiting-phase probe must run BEFORE the optimistic splice trims
      // the trailing rows.
      const initialPhase = this._initialBranchPhase(tab)
      // Optimistic branch promotion: predict the new branch_id and
      // splice synthetic events so the navigator flips to <N+1/N+1>
      // BEFORE the API round-trip. ``latestBranch`` came from the
      // message metadata when the user clicked Edit, so it's the
      // accurate "previous max" for this turn.
      const predictedBranch =
        turnIndex != null && typeof expectedLatestBranch === "number"
          ? expectedLatestBranch + 1
          : null
      let optimisticApplied = false
      if (validTarget && tab) {
        // Keep the user row at ``messageIdx`` visible (with the new
        // content) and drop everything after it — the old assistant
        // response, tool calls, etc. Previously we spliced from
        // ``messageIdx`` itself, which made the edited message vanish
        // until ``_resyncHistory`` ran AFTER the LLM finished. That
        // gave a several-second gap where the chat showed only the
        // streaming reply with the question that prompted it gone.
        // ``_handleUserInput`` dedupes against the visible last-user
        // message, so the WS replay from the new branch won't double
        // it up.
        const msgs = this.messagesByTab[tab]
        const original = msgs[messageIdx]
        const normalized = normalizeMessageContent(newContent)
        const editedRow = {
          ...original,
          eventId: owner.requestId,
          content: normalized.content,
          contentParts: normalized.contentParts,
          rawContent: normalized.rawContent,
          writtenBy: undefined,
        }
        msgs.splice(messageIdx, msgs.length - messageIdx, editedRow)
        if (tab) this._rebuildMessageIndexes(tab)
      }
      if (predictedBranch != null && tab) {
        const injected = this._injectOptimisticBranch(tab, {
          turnIndex,
          branchId: predictedBranch,
          content: newContent,
          requestId: owner.requestId,
        })
        if (injected) {
          this.branchViewByTab[tab] = _viewUpTo(
            this.branchViewByTab[tab],
            turnIndex,
            predictedBranch,
          )
          this._streamingBranchByTab[tab] = {
            turnIndex,
            branchId: predictedBranch,
          }
          this._expectWork(tab)
          this._rebuildMessages(tab)
          optimisticApplied = true
        }
      }
      const requestId = owner.requestId
      this._setBranchOperation(tab, {
        type: "edit",
        phase: initialPhase || "starting",
        turnIndex,
        predictedBranch,
        requestId,
        instanceGeneration: this._instanceGeneration,
      })
      try {
        const { agentAPI } = await import("@/platform/api/api")
        if (!this._branchOpOwned(owner)) return this._branchOpSuperseded(tab)
        const [sid, cid] = [owner.graphId, tab]
        // Pass the user's ORIGINAL branch selection (pre-optimistic)
        // so the backend reloads its in-memory conversation under the
        // subtree the user was viewing when they clicked Edit. The
        // predicted-branch override we wrote into ``branchViewByTab``
        // above is only for our own navigator; the backend doesn't
        // know about it yet (it opens that branch itself).
        const branchView = previousBranchView
        let editResponse
        try {
          editResponse = await agentAPI.editMessage(sid, cid, backendIdx, newContent, {
            turnIndex,
            userPosition,
            branchView,
            attachments: Array.isArray(target.attachments) ? target.attachments : [],
            requestId,
            locator,
            onBusy: "clear",
          })
        } catch (e) {
          // A dead view must not roll back or resync against new state.
          if (!this._branchOpOwned(owner)) {
            return this._branchOpSuperseded(tab)
          }
          // A lost response retains the speculative branch until history confirms it.
          if (tab && (optimisticApplied || validTarget) && this._requestMayStillBeRunning(e)) {
            console.warn("Edit transport error; keeping optimistic branch:", e)
            this._scheduleBranchResync(tab)
            return this._branchOperationResult(true, tab, this.branchOperationByTab[tab])
          }
          delete this._branchResyncPendingByTab[tab]
          if (previousMessages && tab) this._restoreMessages(tab, previousMessages)
          if (optimisticApplied && tab) {
            if (previousEvents !== undefined) {
              if (previousEvents == null) delete this.eventsByTab[tab]
              else this._setEvents(tab, previousEvents)
            }
            if (previousBranchView != null) {
              this.branchViewByTab[tab] = previousBranchView
            } else {
              delete this.branchViewByTab[tab]
            }
            if (previousStreaming != null) {
              this._streamingBranchByTab[tab] = previousStreaming
            } else {
              delete this._streamingBranchByTab[tab]
            }
            this.processingByTab[tab] = previousProcessing
          }
          if (e?.superseded) {
            this.branchOperationByTab[tab] = null
            return this._branchOpSuperseded(tab)
          }
          console.warn("Failed to edit message:", e)
          this._scheduleBranchResync(tab)
          const error = this._failBranchOperation(tab, e)
          return this._branchOperationResult(false, tab, null, error)
        }
        if (!this._branchOpOwned(owner)) {
          return this._branchOpSuperseded(tab)
        }
        if (turnIndex != null && editResponse?.branch_id != null) {
          const realTurn = editResponse.turn_index ?? turnIndex
          this._markBranchResyncPending(tab, {
            expectedBranchByTurn: { [realTurn]: editResponse.branch_id },
          })
          this._reconcileBranchOperation(tab, realTurn, editResponse.branch_id, requestId, {
            turnIndex,
            predictedBranch,
          })
        }
        // The edit is committed server-side from here on — resync
        // failures must not roll it back or reopen the editor.
        try {
          const resynced = await this._resyncHistory(tab, { branchOwner: owner })
          if (!this._branchOpOwned(owner)) return this._branchOpSuperseded(tab)
          if (resynced === false) this._scheduleBranchResync(tab)
        } catch (e) {
          if (!this._branchOpOwned(owner)) return this._branchOpSuperseded(tab)
          this._scheduleBranchResync(tab)
        }
        if (!this._branchOpOwned(owner)) return this._branchOpSuperseded(tab)
        if (editResponse?.execution_error) {
          this.processingByTab[tab] = false
          this._failBranchOperation(tab, editResponse.execution_error)
        }
        return this._branchOperationResult(
          true,
          tab,
          this.branchOperationByTab[tab],
          editResponse?.execution_error || null,
        )
      } catch (e) {
        if (!this._branchOpOwned(owner)) return this._branchOpSuperseded(tab)
        console.warn("Failed to edit message:", e)
        const error = this._failBranchOperation(tab, e)
        return this._branchOperationResult(false, tab, null, error)
      }
    },

    /** Rewind conversation to a point (drop later messages). */
    async rewindTo(messageIdx) {
      if (!this._instanceId) return
      const tab = this.activeTab
      if (!tab || tab.startsWith("ch:")) return
      // Rewind failures only record a message; going through
      // ``_failBranchOperation`` would clear the busy marker of an
      // edit/regenerate still running on the same tab.
      if (!this.historyEditSupported(tab)) {
        this.branchOperationErrorByTab[tab] = "This creature cannot rewind its conversation history"
        return
      }
      try {
        const { agentAPI } = await import("@/platform/api/api")
        const [sid, cid] = [this._instanceGraphId, tab]
        await agentAPI.rewindTo(sid, cid, messageIdx)
        await this._resyncHistory(tab)
      } catch (e) {
        console.warn("Failed to rewind:", e)
        this.branchOperationErrorByTab[tab] = apiErrorDetail(e)
      }
    },

    _historyBranchComplete(tab, events) {
      const pending = this._branchResyncPendingByTab[tab]
      const expectedBranchByTurn = pending?.expectedBranchByTurn || {}
      let complete = true
      if (Object.keys(expectedBranchByTurn).length) {
        const parentPaths = _indexParentPaths(events)
        const expected = new Map(
          Object.entries(expectedBranchByTurn).map(([turn, branch]) => [
            Number(turn),
            Number(branch),
          ]),
        )
        complete = [...expected].every(([turn, branch]) =>
          events.some((evt) => {
            if (evt?._optimistic || evt?.turn_index !== turn || evt?.branch_id !== branch) {
              return false
            }
            const path = parentPaths.get(evt?.event_id) || branchPathPairs(evt?.parent_branch_path)
            return [...expected].every(([parentTurn, parentBranch]) => {
              if (parentTurn >= turn) return true
              return path.some(([t, b]) => t === parentTurn && b === parentBranch)
            })
          }),
        )
      } else if (pending?.active && Object.hasOwn(pending, "baselineMaxEventId")) {
        const fetchedMax = this._maxEventId(events)
        if (pending.baselineMaxEventId != null) {
          complete = fetchedMax != null && fetchedMax > pending.baselineMaxEventId
        } else {
          complete = _physicalFingerprint(events) !== pending.baselinePhysicalFingerprint
        }
      }
      return complete
    },

    /** Re-fetch conversation history from the backend and rebuild the
     *  local message list. Called after edit/regenerate/rewind so the
     *  frontend matches the backend's truncated conversation.
     *
     *  Robustness: ALWAYS rebuild messages from whatever events the
     *  backend has at the moment of the call, even when the expected
     *  branch hasn't promoted yet. Earlier this method bailed early on
     *  ``!complete`` and left ``messagesByTab[tab]`` untouched — which
     *  meant edit+regen flashed an empty chat (because ``editMessage``
     *  pre-splices the local list before awaiting the API call). The
     *  retry timer would eventually pick up the late-arriving branch
     *  events, but in the gap the user saw their message vanish.
     *
     *  We split the two concerns:
     *  1. Render now: rebuild from whatever events landed.
     *  2. Promote: keep retrying until ``branchSelection`` matches the
     *     expected branch_id, so the ``<N/M>`` navigator settles on the
     *     right value.
     */
    async _resyncHistory(tab = this.activeTab, options = {}) {
      const generation = this._instanceGeneration
      const stood = this._standOf(tab)
      const read = await this._readHistory(tab, options)
      if (generation === this._instanceGeneration && !options.initialLoad)
        this._readPassedAgain(tab, !read && !isUpToDate(null, stood, this._standOf(tab)))
      return read
    },

    /** Ask again for a history that was out of date before it came; the end of a turn asks by itself. */
    _readPassedAgain(tab, passed) {
      const times = this._readsAgainByTab[tab] || 0
      if (passed && times < READS_AGAIN && !this.processingByTab[tab]) {
        this._readsAgainByTab[tab] = times + 1
        this._scheduleBranchResync(tab)
      } else delete this._readsAgainByTab[tab]
    },

    async _readHistory(tab, options) {
      this.memoryRevision += 1
      const hostId = this._instanceHostId
      const hostCurrent = () =>
        hostId === this._instanceHostId && hostId === useHostsStore().activeHostId
      if (!this._instanceId || !tab || !hostCurrent()) return false
      const branchOwned = () => !options.branchOwner || this._branchOpOwned(options.branchOwner)
      if (!branchOwned()) return false
      // Per-tab request sequence. Two resyncs for the same tab can be in
      // flight at once (e.g. a processing_end resync racing a branch-op
      // retry); the one that STARTED LATER is authoritative. Capture our
      // id now and, after the await, bail if a newer request has since
      // bumped the counter — applying our older payload would clobber
      // the newer view (resurrect old branch content / prune jobs the
      // newer resync restored).
      const requestId = (this._historyRequestSeqByTab[tab] =
        (this._historyRequestSeqByTab[tab] || 0) + 1)
      const instanceGeneration = options.generation ?? this._instanceGeneration
      const stood = this._standOf(tab)
      const requestedInstanceId = this._instanceId
      const requestCurrent = (payload) =>
        hostCurrent() &&
        branchOwned() &&
        requestId === this._historyRequestSeqByTab[tab] &&
        this._instanceId === requestedInstanceId &&
        this._instanceGeneration === instanceGeneration &&
        isUpToDate(payload, stood, this._standOf(tab))
      const canApply = (read) =>
        requestCurrent(read?.payload) && !this._heldFollowUpBlocksRead(tab, read?.payload)
      const preFetchMessages = options.initialLoad ? this.messagesByTab[tab] || [] : null
      try {
        // Capture BEFORE the fetch: a tab-owned job that starts while
        // this request is in flight is newer than the history it
        // returns, so job-reconciliation must not prune it.
        const fetchedAt = Date.now()
        const controller = _historyPageMap(this).get(tab)
        if (!options.full && (options.initialLoad || controller)) {
          // Reconnect keeps an established paged range: only a tab with no
          // range yet needs the reset that a fresh initialize performs.
          const result = !controller?.getState().historyId
            ? await this.initHistoryPage(tab, { canApply })
            : await this.refreshHistoryHead(tab, { canApply })
          if (result.resetRequired) {
            const fresh = await this.initHistoryPage(tab, { canApply })
            return fresh.applied || fresh.deferred || false
          }
          return result.applied || result.deferred || false
        }
        const data = await terrariumAPI.getHistory(this._instanceGraphId, tab)
        if (!canApply({ payload: data })) {
          return false
        }
        if (data?.history_page) {
          const result = await this._controllerForTab(tab).initialize(data, canApply)
          return result.applied || result.deferred || false
        }
        if (controller) controller.reset()
        if (!data?.events) {
          if (this._branchResyncPendingByTab[tab]?.active) return false
          if (Array.isArray(data?.messages)) {
            const branchSelection = new Map()
            adoptLocalCommandResultSelections(
              this._pendingCommandResultContextsByTab[tab],
              this._localCommandResultsByTab[tab],
              branchSelection,
            )
            this._setMessages(
              tab,
              mergeLocalCommandResults(
                _convertHistory(data.messages),
                this._localCommandResultsByTab[tab],
                branchSelection,
              ),
            )
          }
          this._readWorkOfWhole(tab, data)
          if (this.tokenUsage[tab]) this.tokenUsage[tab].partial = false
          return true
        }
        if (options.initialLoad && data.events.length === 0 && !data.messages?.length) {
          const messages = (preFetchMessages || []).filter((message) => !isLocalAnswer(message))
          const branchSelection = new Map()
          adoptLocalCommandResultSelections(
            this._pendingCommandResultContextsByTab[tab],
            this._localCommandResultsByTab[tab],
            branchSelection,
          )
          this._setMessages(
            tab,
            mergeLocalCommandResults(
              messages,
              this._localCommandResultsByTab[tab],
              branchSelection,
            ),
          )
          this._readWorkOfWhole(tab, data)
          if (this.tokenUsage[tab]) this.tokenUsage[tab].partial = false
          return true
        }

        // Out-of-order guard by content: a response whose newest
        // persisted event predates what we already applied for this tab
        // is stale and must not clobber it. event_id is monotonic and
        // append-only, so a lower max means an earlier backend snapshot.
        // Branch ops are exempt — a pending regen/edit legitimately
        // presents a smaller live view until the new branch lands, and
        // the completeness logic below governs that case.
        const branchOpActive = !!this._branchResyncPendingByTab[tab]?.active
        const incomingMax = this._maxEventId(data.events)
        const watermark = this._appliedMaxEventIdByTab[tab]
        if (
          !branchOpActive &&
          incomingMax != null &&
          watermark != null &&
          incomingMax < watermark
        ) {
          return true
        }

        // Check completeness BEFORE touching state. If a branch op is
        // pending (regen / edit-and-rerun) and the expected new branch
        // hasn't landed in /history yet, do NOT clobber the optimistic
        // ``eventsByTab`` / ``messagesByTab`` with stale data.
        //
        // Bug class fixed here (user-reported): with an edit pending
        // for ``turn=1, expected_branch=2``, a /history fetch that
        // races ahead of backend persistence may return ONLY old
        // branch events. ``_resolveSelectedBranches`` then falls back
        // to ``Math.max(candidates)=1`` (old branch), and the rebuild
        // POPS the old branch's content onto the screen — even though
        // ``branchView[1]=2``. Plus this used to return ``false`` →
        // ``ChatMessage.confirmEdit`` re-opens the edit panel with
        // the user's text. Guarding the rebuild keeps the optimistic
        // UI visible until the new branch lands.

        if (!this._historyBranchComplete(tab, data.events)) {
          // Don't replace events / rebuild — keep optimistic state
          // visible. Schedule a retry so the navigator eventually
          // catches up once the new branch is fully written.
          this._scheduleBranchResync(tab)
          // Return true so callers (editMessage / regenerate) don't
          // treat this as a hard failure that re-opens the edit panel.
          // The retry timer will reconcile when the backend catches up.
          return true
        }

        // Cache fresh events. PRESERVE the user's branch overrides:
        // wiping ``branchViewByTab`` here was the historical source of
        // "I switched to branch 1 of turn 2, did an unrelated action,
        // and was yanked back to the latest branch."
        this._endBranchOperation(tab, data.events, data)
        this._adoptAuthoritativeBranchView(tab, data.branch_view, data.events)
        if (!this.branchViewByTab[tab]) this.branchViewByTab[tab] = {}
        const prepared = _prepareReplayEvents(data.events, this.branchViewByTab[tab])
        this._setEvents(tab, prepared.events)
        this._adoptInlineUiStates(tab, prepared.events)
        this._restoreTokenUsage(tab, prepared.events, true)
        if (this.tokenUsage[tab]) this.tokenUsage[tab].partial = false
        this._rebuildMessages(tab, fetchedAt, prepared)
        const scope = scopeOfStoreId(this.$id) || "default"
        this.attentionByTab[tab] = restoreAttentionFromHistory(
          this.eventsByTab[tab],
          this.attentionByTab[tab] || createAttentionState(),
        )
        publishAttention(scope, tab, this.attentionByTab[tab])
        // Advance the applied-history watermark so a later out-of-order
        // response carrying an older snapshot is rejected above.
        if (incomingMax != null) this._appliedMaxEventIdByTab[tab] = incomingMax
        this._readWorkOfWhole(tab, data)
        delete this._branchResyncPendingByTab[tab]
        return true
      } catch (e) {
        console.warn("Failed to resync history:", e)
        // A removed creature has no history and starts no more turns.
        if (e?.response?.status === 404 && requestCurrent()) this._releaseHeldFollowUp(tab)
        if (options.suppressErrors) return false
        throw e
      } finally {
        this._scheduleHeldFollowUpCheck(tab)
      }
    },

    /**
     * Rebuild ``messagesByTab[tab]`` from the cached event log,
     * applying the current ``branchViewByTab[tab]`` override. Returns the id
     * of the assistant row the log leaves open, if any.
     */
    _rebuildMessages(tab, fetchedAt = null, prepared = null, liveJobIds = null, ahead = null) {
      const events = this.eventsByTab[tab]
      if (!events) return
      const branchView = this.branchViewByTab[tab] || null
      // Canonical history is the liveness authority (see _loadHistory):
      // the backend withholds synthetic terminals for still-live jobs,
      // so a terminal in the cached log means the job is dead.
      const replay =
        ahead ??
        (prepared
          ? _replayPreparedEvents([], prepared, tab)
          : _replayEvents([], events, branchView, tab))
      const { messages, pendingJobs } = replay
      if (liveJobIds == null && _historyPageMap(this).has(tab)) {
        const appliedMax = this._appliedMaxEventIdByTab[tab]
        for (const event of events) {
          const jobId = jobOf(event)
          if (
            (event.type === "tool_call" || event.type === "subagent_call") &&
            typeof event.event_id === "number" &&
            appliedMax != null &&
            event.event_id <= appliedMax &&
            !this.runningJobs[jobId]
          )
            delete pendingJobs[jobId]
        }
        for (const message of messages) {
          for (const part of message.parts || []) {
            if (
              part.type === "tool" &&
              part.status === "running" &&
              part.jobId &&
              (!pendingJobs[part.jobId] ||
                this._findToolPart(tab, this.messagesByTab[tab] || [], part.name, part.jobId)
                  ?.status === "interrupted")
            ) {
              part.status = "interrupted"
              delete pendingJobs[part.jobId]
            }
          }
        }
      }
      if (_historyPageMap(this).get(tab)?.kind === "saved") liveJobIds = []
      // How work went on that a machine had when it left is not known here.
      if (Array.isArray(liveJobIds) && !this.machineAwayAt(tab)) {
        const live = new Set(liveJobIds)
        for (const message of messages) {
          for (const part of message.parts || []) {
            if (part.type === "tool" && part.status === "running" && !live.has(part.jobId)) {
              part.status = "interrupted"
              delete pendingJobs[part.jobId]
              if (
                fetchedAt != null &&
                this.runningJobs[part.jobId]?.tab === tab &&
                this.runningJobs[part.jobId].startedAt <= fetchedAt
              )
                delete this.runningJobs[part.jobId]
            }
          }
        }
      }
      const branchSelection = replay.branchMetadata.branchSelection
      adoptLocalCommandResultSelections(
        this._pendingCommandResultContextsByTab[tab],
        this._localCommandResultsByTab[tab],
        branchSelection,
      )
      this._setMessages(
        tab,
        mergeLocalCommandResults(messages, this._localCommandResultsByTab[tab], branchSelection),
      )
      // Canonical history is authoritative for this tab's running jobs.
      // ``fetchedAt`` (set only by _resyncHistory) unlocks removals of
      // tab-owned jobs the history no longer lists; branch-switch
      // rebuilds pass null and only add/merge.
      this._reconcileRunningJobs(tab, pendingJobs, fetchedAt, liveJobIds)
      return replay.openRow?.id ?? null
    },

    /**
     * Show the versions that the creature goes on with, unless the user looks at others.
     * ``events`` are the ones about to be shown.
     */
    _adoptAuthoritativeBranchView(tab, view, events = this.eventsByTab[tab]) {
      const normalized = _normalizeBranchView(view)
      if (!tab || !Object.keys(normalized).length) return
      this._servedBranchByTab[tab] = normalized
      if (this.branchOperationByTab[tab]) return
      const own = this._browsedBranchByTab[tab] && this.branchViewByTab[tab]
      if (own && !_isServedView(events || [], own, normalized)) return
      delete this._browsedBranchByTab[tab]
      this.branchViewByTab[tab] = { ...normalized }
    },

    /**
     * Switch the active branch for a turn. Re-runs replay against
     * the cached event log; no network round-trip.
     *
     * When the user switches AWAY from the streaming branch (or
     * back to it), schedule a quick resync so any chunks dropped
     * by the branch-isolation gate while they were elsewhere get
     * pulled in from the persisted event log.
     */
    selectBranch(turnIndex, branchId, tabOverride = null) {
      const tab = tabOverride || this.activeTab
      if (!tab || this.branchOperationByTab[tab]) return false
      const view = { ...(this.branchViewByTab[tab] || {}), [turnIndex]: branchId }
      const events = this.eventsByTab[tab] || []
      const parentPaths = _indexParentPaths(events)
      const streaming = this._streamingBranchByTab[tab]
      if (streaming && streaming.turnIndex > turnIndex && !streaming.parentBranchPath) {
        const previous = _resolveSelectedBranches(
          events,
          parentPaths,
          this.branchViewByTab[tab],
          false,
        )
        streaming.parentBranchPath = [...previous].filter(
          ([turn]) => turn > 0 && turn < streaming.turnIndex,
        )
      }
      const selected = _resolveSelectedBranches(events, parentPaths, view, false, streaming)
      for (const turn of Object.keys(view)) {
        if (Number(turn) > turnIndex && selected.get(Number(turn)) !== view[turn]) delete view[turn]
      }
      if (
        streaming &&
        streaming.turnIndex > turnIndex &&
        !Object.prototype.hasOwnProperty.call(view, streaming.turnIndex) &&
        selected.get(streaming.turnIndex) === streaming.branchId &&
        !events.some(
          (event) =>
            event?.turn_index === streaming.turnIndex && event?.branch_id === streaming.branchId,
        )
      ) {
        view[streaming.turnIndex] = streaming.branchId
      }
      const served = this._servedBranchByTab[tab]
      const isServed = _isServedView(events, view, served)
      this.branchViewByTab[tab] = isServed ? { ...view, ...served } : view
      if (isServed) delete this._browsedBranchByTab[tab]
      else this._browsedBranchByTab[tab] = true
      // What was sent belongs to the path it was sent on.
      _arrived(this.messagesByTab[tab])
      this._rebuildMessages(tab)
      // If a stream is still in flight on this tab, an off-branch
      // switch may have missed chunks; the on-branch path back also
      // benefits from a fresh pull of persisted chunks.
      if (this._streamingBranchByTab[tab]) {
        this._scheduleBranchResync(tab)
      }
      return true
    },

    /**
     * Replace a tab's message array wholesale — the single choke point
     * every rebuild goes through. Reuses previous message/part objects,
     * also those of the live stream that the log now holds, so component
     * props keep their identity, then refreshes the per-tab lookup indexes.
     */
    _setMessages(tab, next) {
      const holds = this.unsavedByTab[tab] ? next?.findLast(isSavingNote) : null
      next = next?.filter((row) => row === holds || !isSavingNote(row))
      const prev = toRaw(this._seenIn(tab, next))?.map(toRaw)
      if (Array.isArray(prev) && Array.isArray(next)) {
        next = withOnTheirWay(prev, next)
        const byId = new Map()
        for (const m of prev) if (m?.id != null) byId.set(m.id, m)
        const continued = continuedRows(prev, next)
        if (this.machineAwayAt(tab) || this._copyShownByTab[tab])
          next = withCutAnswer(prev, next, continued)
        for (let i = 0; i < next.length; i++) {
          const fresh = next[i]
          const same = fresh?.id != null ? byId.get(fresh.id) : undefined
          const old = same ?? continued.get(i)
          if (old && old !== toRaw(fresh)) {
            updateRow(old, fresh, { live: !same })
            _endAnswer(old, fresh)
            next[i] = old
          }
        }
      }
      this.messagesByTab[tab] = next
      this._keepOwnWidgetStates(tab)
      this._keepOwnAnswers(tab)
      this._rebuildMessageIndexes(tab)
      this._touchPearls(tab)
      const queue = this.queuedMessagesByTab[tab]
      if (queue?.length) {
        const ids = (next || []).flatMap((row) => [row.eventId, row.saidAs])
        const said = new Set(ids.filter(Boolean))
        this.queuedMessagesByTab[tab] = queue.filter((message) => !said.has(message.eventId))
      }
      this._settleArrived(tab)
    },

    _touchPearls(tab) {
      this.pearlRevisionByTab[tab] = (this.pearlRevisionByTab[tab] || 0) + 1
    },

    /** A creature made a version: add its card to the branch on view. A deletion and its end have none. */
    _handlePearlVersion(source, data) {
      if (!source || !data.version_id) return
      this.pearlVersionsHeard[data.version_id] = true
      this._touchPearls(source)
      if (isPearlReturn(data)) {
        const page = this._findWidgetMessage(source, data.pearl_id)
        if (page) page.closed = false
      }
      if (isPearlDeletion(data) || isPearlReturn(data)) return
      if (!this._frameMatchesViewedBranch(source, data)) return
      const message = _pearlMessage(data)
      if (!(this.messagesByTab[source] || []).some((row) => row.id === message.id))
        this._addMsg(source, message)
    },

    /** Restore a previously captured array (rollback) — identities are
     * already correct; only the indexes need a rebuild. */
    _restoreMessages(tab, arr) {
      this.messagesByTab[tab] = arr
      this._rebuildMessageIndexes(tab)
    },

    _rebuildMessageIndexes(tab) {
      if (!tab) return
      const idx = _tabIndexes(this, tab)
      idx.tools.clear()
      idx.channelIds.clear()
      const msgs = this.messagesByTab[tab]
      if (!Array.isArray(msgs)) return
      if (tab.startsWith("ch:")) {
        nameSenders(this, msgs)
        for (const m of msgs) {
          if (m?.id != null) idx.channelIds.add(m.id)
          if (m?.message_id != null) idx.channelIds.add(m.message_id)
        }
      }
      for (const m of msgs) _indexMsgToolsInto(idx, m)
    },

    _indexMessage(tab, msg) {
      if (!tab || !msg) return
      const idx = _tabIndexes(this, tab)
      if (tab.startsWith("ch:")) {
        if (msg.id != null) idx.channelIds.add(msg.id)
        if (msg.message_id != null) idx.channelIds.add(msg.message_id)
      }
      _indexMsgToolsInto(idx, msg)
    },

    _indexToolPart(tab, part, msgs = null) {
      if (!tab) return
      if (part?.type !== "tool" || !part.jobId) return
      // ``part`` is the raw object the caller constructed; the array
      // push makes Vue create a reactive proxy around it. The job-id
      // index must hold that proxy — mutating the raw target bypasses
      // Vue's triggers and leaves computed status icons cached as
      // "running" even after tool_done/tool_error.
      if (Array.isArray(msgs) && msgs.length) {
        const tail = msgs[msgs.length - 1]
        const parts = tail?.parts
        const rendered = Array.isArray(parts) ? parts[parts.length - 1] : null
        if (rendered && (rendered.id === part.id || rendered.jobId === part.jobId)) {
          part = rendered
        }
      }
      _tabIndexes(this, tab).tools.set(part.jobId, part)
    },

    _hasChannelMessage(tab, id) {
      const idx = _tabIndexes(this, tab)
      if (idx.channelIds.size === 0) {
        const msgs = this.messagesByTab[tab]
        if (Array.isArray(msgs)) {
          for (const m of msgs) {
            if (m?.id != null) idx.channelIds.add(m.id)
            if (m?.message_id != null) idx.channelIds.add(m.message_id)
          }
        }
      }
      return idx.channelIds.has(id)
    },

    /**
     * Find a tool part by job_id (reliable, any status) or name (running only).
     * Job-id lookups hit the per-tab index; the scans below are the
     * fallback for parts the index hasn't seen (and reseed it).
     */
    _findToolPart(tab, msgs, name, jobId) {
      if (jobId) {
        const hit = _tabIndexes(this, tab).tools.get(jobId)
        if (hit) return hit
      }
      for (let i = msgs.length - 1; i >= 0; i--) {
        const msg = msgs[i]
        if (!msg.parts) continue
        for (let j = msg.parts.length - 1; j >= 0; j--) {
          const p = msg.parts[j]
          if (p.type !== "tool") continue
          // Match by job_id: any status (handles replay "running" + live "running")
          if (jobId && p.jobId === jobId) {
            if (tab) _tabIndexes(this, tab).tools.set(jobId, p)
            return p
          }
        }
      }
      // Fallback: match by name, running status only
      for (let i = msgs.length - 1; i >= 0; i--) {
        const msg = msgs[i]
        if (!msg.parts) continue
        for (let j = msg.parts.length - 1; j >= 0; j--) {
          const p = msg.parts[j]
          if (
            p.type === "tool" &&
            p.name === name &&
            p.status === "running" &&
            (!jobId || !p.jobId)
          )
            return p
        }
      }
      return null
    },

    /**
     * Find a sub-agent part. Indexed job_id match first, then name,
     * then any running sub-agent (scans below double as the index
     * seeding fallback). With ``exact`` only the job id counts.
     */
    _findSubagentPart(tab, msgs, saName, saJobId, exact = false) {
      // 1. Match by job_id (most reliable - connects sub-agent tool events to parent)
      if (saJobId) {
        const hit = _tabIndexes(this, tab).tools.get(saJobId)
        if (hit && hit.kind === "subagent") return hit
        for (let i = msgs.length - 1; i >= 0; i--) {
          const msg = msgs[i]
          if (!msg.parts) continue
          for (let j = msg.parts.length - 1; j >= 0; j--) {
            const p = msg.parts[j]
            if (p.type === "tool" && p.kind === "subagent" && p.jobId === saJobId) return p
          }
        }
      }
      if (exact) return null
      // 2. Match by name (exact or partial - handles "researcher" matching "agent_researcher[abc]")
      if (saName) {
        for (let i = msgs.length - 1; i >= 0; i--) {
          const msg = msgs[i]
          if (!msg.parts) continue
          for (let j = msg.parts.length - 1; j >= 0; j--) {
            const p = msg.parts[j]
            if (p.type !== "tool" || p.kind !== "subagent" || p.status !== "running") continue
            if (p.name === saName) return p
            // Partial match: "researcher" in "agent_researcher[abc123]"
            if (p.name.includes(saName)) return p
          }
        }
      }
      // 3. Last resort: any running sub-agent
      for (let i = msgs.length - 1; i >= 0; i--) {
        const msg = msgs[i]
        if (!msg.parts) continue
        for (let j = msg.parts.length - 1; j >= 0; j--) {
          const p = msg.parts[j]
          if (p.type === "tool" && p.kind === "subagent" && p.status === "running") return p
        }
      }
      return null
    },

    _inputEchoIdentity(data) {
      return (
        data.pending_id ||
        data.request_id ||
        (typeof data.event_id === "string" ? data.event_id : null)
      )
    },

    _inputEchoMatch(rows, data, queued = false) {
      const identity = this._inputEchoIdentity(data)
      if (identity) return rows.findIndex((row) => row.role === "user" && row.eventId === identity)
      const target = contentSignature(data.content)
      const candidates = rows
        .map((row, index) => ({ row, index }))
        .filter(
          ({ row }) =>
            row.role === "user" &&
            (queued || row._inputEchoPending) &&
            (queued || !row._inputEchoConfirmed) &&
            contentSignature(row.rawContent ?? row.contentParts ?? row.content) === target,
        )
      return candidates.length === 1 ? candidates[0].index : -1
    },

    _handleUserInput(source, data) {
      if (!source || !this.messagesByTab[source]) return
      if (!this._frameMatchesViewedBranch(source, data)) return
      const normalized = normalizeMessageContent(data.content)
      const now = Date.now()
      const rows = this.messagesByTab[source]
      const queue = this.queuedMessagesByTab[source] || []
      const queuedIndex = this._inputEchoMatch(queue, data, true)
      const row = queue[queuedIndex]
      const waited = row?.waitsFor || row?.unsent || row?.awaitsLink
      if (row && (!waited || this.processingByTab[source])) {
        Object.assign(row, normalized, { _inputEchoConfirmed: true })
        delete row.waitsFor
        delete row.awaitsLink
        delete row.unsent
        return
      }
      // What waited for a machine that is back, or for the user, starts a turn at once.
      if (queuedIndex >= 0) queue.splice(queuedIndex, 1)
      const idx = this._inputEchoMatch(rows, data)
      const fields = {
        content: normalized.content,
        contentParts: normalized.contentParts,
        rawContent: normalized.rawContent,
        eventId: this._inputEchoIdentity(data) || (idx >= 0 ? rows[idx].eventId : undefined),
        way: data.way,
        _inputEchoConfirmed: true,
      }
      if (idx >= 0) {
        Object.assign(rows[idx], fields)
        this._changedHere(source)
        return
      }
      this._addMsg(source, {
        id: data.event_id != null ? `u_sync_${data.event_id}` : `u_sync_${_newRequestId()}`,
        role: "user",
        ...fields,
        timestamp: data.timestamp || new Date((data.ts || now / 1000) * 1000).toISOString(),
      })
    },

    _handleUserInputInjected(source, data) {
      // Backend just folded a buffered ``user_input`` into the
      // current turn (Feat 3 mid-turn drain). If the FE had a
      // matching ``queuedMessagesByTab[source]`` entry — the typical
      // path when the user typed during processing — promote that
      // exact entry to the visible chat. If no match exists (e.g.
      // a programmatic/trigger injection), append a fresh user
      // bubble so the model's view stays consistent with the chat.
      if (!source) return
      if (!this.messagesByTab[source]) return
      const queue = this.queuedMessagesByTab[source] || []
      const idx = this._inputEchoMatch(queue, data, true)
      if (idx !== -1) {
        // Snapshot a fresh object before splicing — mutating + reusing
        // the reactive proxy that just left ``queuedMessagesByTab`` has
        // historically caused render hiccups when both collections
        // briefly track the same identity. Building a clean clone
        // detaches the new message from the queue's reactivity graph.
        const original = queue[idx]
        queue.splice(idx, 1)
        // Close the currently-streaming assistant (if any) before
        // pushing user(B). Without this, the next text_chunk's
        // ``_ensureAssistantMsg`` reuses the same assistant because
        // it's still ``_streaming``, folding round-2 chunks into the
        // round-1 bubble — same bug class as the replay path.
        this._closeStreamingAssistant(source)
        this._addMsg(source, {
          id: original.id,
          role: "user",
          ...normalizeMessageContent(data.content),
          eventId: this._inputEchoIdentity(data) || original.eventId,
          _inputEchoConfirmed: true,
          _inputEchoPending: false,
          timestamp: original.timestamp,
          injectedMidTurn: true,
        })
        return
      }
      const existing = this._inputEchoMatch(this.messagesByTab[source], data)
      if (existing < 0) this._closeStreamingAssistant(source)
      this._handleUserInput(source, data)
      const identity = this._inputEchoIdentity(data)
      const row = identity
        ? this.messagesByTab[source].find((item) => item.eventId === identity)
        : this.messagesByTab[source].at(-1)
      if (row) row.injectedMidTurn = true
    },

    _closeStreamingAssistant(source) {
      // Mark the currently-streaming assistant (last in
      // ``messagesByTab[source]``) as finished so the NEXT text_chunk
      // starts a fresh assistant via ``_ensureAssistantMsg`` instead
      // of folding into the old one. Used by mid-turn injection paths
      // to keep the interleaving order
      //   [user(A), assistant("to-A"), user(B), assistant("to-B")]
      // visible to the user instead of merging round 1 + round 2 text
      // into one bubble.
      const msgs = this.messagesByTab[source]
      if (!msgs || !msgs.length) return
      const last = _lastTurnRow(msgs)
      if (!last || last.role !== "assistant") return
      last._streaming = false
      if (Array.isArray(last.parts)) {
        for (const p of last.parts) {
          if (p && p.type === "text") p._streaming = false
        }
      }
    },

    /** Mark the channel messages `ids` as answered in the chat of `source`. */
    _noteAnswers(source, ids) {
      if (!ids?.length) return
      const name = creatureNameFor(source, this._rootSourceName)
      for (const [tab, rows] of Object.entries(this.messagesByTab)) {
        if (!tab.startsWith("ch:")) continue
        for (const row of rows) {
          const known = row.answeredBy || []
          if (ids.includes(row.message_id) && !known.includes(name))
            row.answeredBy = [...known, name]
        }
      }
    },

    _handleChannelMessage(data) {
      const tabKey = `ch:${data.channel}`

      if (this.messagesByTab[tabKey]) {
        const existing = this.messagesByTab[tabKey]
        if (data.message_id && this._hasChannelMessage(tabKey, data.message_id)) {
          return
        }
        const id = data.message_id || "ch_" + Date.now()
        const pushed = channelRow(data, normalizeMessageContent(data.content), id)
        existing.push(pushed)
        this._changedHere(tabKey)
        this._indexMessage(tabKey, pushed)
        if (!this.visibleTabs.includes(tabKey)) {
          if (!this.unreadCounts[tabKey]) this.firstUnreadByTab[tabKey] = id
          this.unreadCounts[tabKey] = (this.unreadCounts[tabKey] || 0) + 1
        }
        // A channel has no turns whose end would read it anew.
        if (existing.length > roomFor(this, tabKey)?.most) this._scheduleBranchResync(tabKey)
      }

      const instStore = useInstancesStore()
      if (instStore.current) {
        const ch = instStore.current.channels.find((c) => c.name === data.channel)
        if (ch) ch.message_count = (ch.message_count || 0) + 1
      }
    },

    /** Move queued messages for ``source`` from its hold queue into the
     *  main message list. Other tabs' queues are untouched — they each
     *  flush on their own ``processing_start``. What waits for a machine, and what
     *  was not sent, stays. */
    /** Move the queued messages of a tab into its conversation; `behind` tells which wait on. */
    _promoteQueuedMessages(source, behind = () => false) {
      if (!source) return
      const queue = this.queuedMessagesByTab[source]
      if (!queue || !queue.length) return
      const msgs = this.messagesByTab[source]
      if (!msgs) return
      const stays = (msg) => msg.waitsFor || msg.unsent || behind(msg)
      const waits = queue.filter(stays)
      for (const msg of queue) {
        if (stays(msg)) continue
        delete msg.queued
        delete msg.queuedTab
        const existing = msg.eventId
          ? msgs.find((row) => row.role === "user" && row.eventId === msg.eventId)
          : null
        if (existing) Object.assign(existing, msg)
        else msgs.push(msg)
      }
      this.queuedMessagesByTab[source] = waits
    },

    _ensureAssistantMsg(msgs) {
      let last = _lastTurnRow(msgs)
      if (!last || last.role !== "assistant" || !last._streaming) {
        last = {
          id: "m_" + Date.now(),
          role: "assistant",
          parts: [],
          timestamp: new Date().toISOString(),
          _streaming: true,
        }
        msgs.push(last)
      }
      if (!last.parts) last.parts = []
      return last
    },

    _commitPendingReasoningRound(message) {
      if (!message || !Array.isArray(message.parts)) return
      if (!Number.isInteger(message._pendingReasoningCursor)) return
      message._reasoningCursor = message._pendingReasoningCursor
      message._pendingReasoningCursor = undefined
      const tail = message.parts.length ? message.parts[message.parts.length - 1] : null
      if (tail?.type === "text") {
        tail._roundEnd = true
        tail._streaming = false
      }
    },

    _appendStreamChunk(source, content) {
      const msgs = this.messagesByTab[source]
      if (!msgs) return
      this._changedHere(source)
      this._appendLiveText(msgs, content)
    },

    /** Add streamed text to the open assistant row of ``msgs``. */
    _appendLiveText(msgs, content) {
      const last = this._ensureAssistantMsg(msgs)
      this._commitPendingReasoningRound(last)
      const tail = last.parts.length > 0 ? last.parts[last.parts.length - 1] : null
      if (tail && tail.type === "text" && tail._streaming) {
        tail.content += content
      } else {
        last.parts.push({ type: "text", content, _streaming: true })
      }
    },

    /** Append an assistant-emitted image to the active assistant message.
     *
     * Shape matches the user-image render path in ChatMessage.vue:
     * `{type: "image_url", image_url: {url, detail}, meta: {...}}`.
     * Any streaming text part loses its _streaming flag so further
     * text chunks land in a fresh part after the image.
     */
    _handleAssistantImage(source, data) {
      const msgs = this.messagesByTab[source]
      if (!msgs) return
      const last = this._ensureAssistantMsg(msgs)
      this._commitPendingReasoningRound(last)
      for (const p of last.parts || []) {
        if (p.type === "text") p._streaming = false
      }
      last.parts.push({
        type: "image_url",
        image_url: {
          url: data.url,
          detail: data.detail || "auto",
        },
        meta: data.meta || {},
      })
    },

    _finishStream(source, { keepProcessing = false } = {}) {
      if (source && !keepProcessing) this.processingByTab[source] = false
      // The branch the user just generated on becomes "frozen" — no
      // more chunks arrive for it. The next resync rebuilds messages
      // from canonical events (including the persisted text_chunks),
      // so we drop the streaming-branch target here to free the
      // navigator from the "this is a live target" gate.
      if (source && this._streamingBranchByTab[source]) {
        delete this._streamingBranchByTab[source]
      }
      if (source) delete this._pendingBranchPathByTab[source]
      const msgs = this.messagesByTab[source]
      if (msgs) {
        _arrived(msgs)
        const last = _lastTurnRow(msgs)
        if (last?._streaming) {
          last._streaming = false
          for (const p of last.parts || []) {
            if (p.type === "text") p._streaming = false
          }
        }
      }
    },

    /** Drop a cancelled queued input from the interrupt's follow-up marker. */
    _dropQueuedFollowUpInput(source, eventId) {
      const pending = source ? this._queuedFollowUpByTab[source] : null
      if (!pending || !eventId) return
      pending.ids = pending.ids.filter((id) => id !== eventId)
      if (pending.ids.length) return
      delete this._queuedFollowUpByTab[source]
      if (!pending.holding) return
      // The flush that would have opened the next turn lost its last
      // confirmed input: close the held turn the way processing_end does
      // and resync the now-final history.
      this.branchOperationByTab[source] = null
      this._finishStream(source)
      this._scheduleBranchResync(source)
      void this._resyncHistory(source).catch(() => {})
    },

    /** Release a held follow-up marker on idle, resyncing the final history. */
    _finishQueuedFollowUpHold(source) {
      const pending = source ? this._queuedFollowUpByTab[source] : null
      if (!pending) return
      delete this._queuedFollowUpByTab[source]
      if (pending.holding) void this._resyncHistory(source).catch(() => {})
    },

    /** Whether a held follow-up keeps a current history payload from being
     *  applied. An idle creature has dropped the follow-up, which ends the
     *  hold; ``processing_end`` outdates every read requested before it. */
    _heldFollowUpBlocksRead(source, payload) {
      if (!payload || !this._queuedFollowUpByTab[source]?.holding) return false
      if (payload.is_processing !== false) return true
      if (this.branchOperationByTab[source]) {
        // The pending edit or retry owns the view until it settles.
        delete this._queuedFollowUpByTab[source]
        return true
      }
      this._releaseHeldFollowUp(source)
      return false
    },

    /** End a hold whose follow-up turn is not coming. */
    _releaseHeldFollowUp(source) {
      if (!this._queuedFollowUpByTab[source]?.holding) return
      delete this._queuedFollowUpByTab[source]
      this.processingByTab[source] = false
    },

    /** Re-read history while a follow-up is held: the backend sends no frame
     *  when another Stop or a stopped creature drops the follow-up. */
    _scheduleHeldFollowUpCheck(source) {
      const pending = this._queuedFollowUpByTab[source]
      if (!pending?.holding || this._branchResyncTimers[source]) return
      this._branchResyncTimers[source] = setTimeout(() => {
        delete this._branchResyncTimers[source]
        if (this._queuedFollowUpByTab[source] !== pending) return
        void this._resyncHistory(source, { suppressErrors: true })
      }, HELD_FOLLOW_UP_CHECK_MS)
    },

    _addMsg(tabKey, msg) {
      if (!this.messagesByTab[tabKey]) this.messagesByTab[tabKey] = []
      if (
        msg?.role === "user" &&
        typeof msg?.eventId === "string" &&
        msg.eventId.startsWith("c_") &&
        this._pendingCommandResultContextsByTab[tabKey]?.length
      ) {
        const pending = this._pendingCommandResultContextsByTab[tabKey] || []
        const currentSelection = _commandResultBranchSelection(
          this.eventsByTab[tabKey],
          this.branchViewByTab[tabKey] || null,
        )
        const remaining = bindLocalCommandResultContexts(
          pending,
          this._localCommandResultsByTab[tabKey],
          msg,
          currentSelection,
        )
        if (remaining.length) {
          this._pendingCommandResultContextsByTab[tabKey] = remaining
        } else {
          delete this._pendingCommandResultContextsByTab[tabKey]
        }
      }
      this.messagesByTab[tabKey].push(msg)
      this._indexMessage(tabKey, msg)
      this._changedHere(tabKey)
    },

    captureCommandResultContext(tabKey) {
      const events = this.eventsByTab[tabKey]
      const branchSelection = _commandResultBranchSelection(
        events,
        this.branchViewByTab[tabKey] || null,
      )
      return captureLocalCommandResultContext(
        this.messagesByTab[tabKey],
        Array.isArray(events),
        branchSelection,
      )
    },

    registerCommandResultContext(tabKey) {
      const context = registerLocalCommandResultContext(
        this.captureCommandResultContext(tabKey),
        ++this._commandResultDispatchSeq,
      )
      if (!this._pendingCommandResultContextsByTab[tabKey]) {
        this._pendingCommandResultContextsByTab[tabKey] = []
      }
      this._pendingCommandResultContextsByTab[tabKey].push(context)
      return context
    },

    releaseCommandResultContext(tabKey, context) {
      const pending = this._pendingCommandResultContextsByTab[tabKey]
      if (!pending?.length || !context) return
      const remaining = releaseLocalCommandResultContext(pending, context)
      if (remaining.length) {
        this._pendingCommandResultContextsByTab[tabKey] = remaining
      } else {
        delete this._pendingCommandResultContextsByTab[tabKey]
      }
    },

    /** Show the answer to a command that went over the chat, in place of the line sent. */
    _showTypedCommandAnswer(tabKey, data) {
      const command = data.command || ""
      for (const rows of [this.queuedMessagesByTab[tabKey], this.messagesByTab[tabKey]]) {
        const at = (rows || []).findIndex((row) => row.eventId && row.content === command)
        if (at < 0) continue
        rows.splice(at, 1)
        break
      }
      const text = data.answer || data.detail || ""
      const response =
        data.activity_type === "command_error"
          ? { error: text, answer_id: data.answer_id }
          : { output: text, data: data.shown || data.data || null, answer_id: data.answer_id }
      const context = this.registerCommandResultContext(tabKey)
      if (Number.isInteger(context.anchorIndex)) {
        const rows = (this.messagesByTab[tabKey] || []).filter((row) => !isLocalAnswer(row))
        context.anchorIndex = placeGiven(rows, data.given_at)
      }
      this.addCommandResult(tabKey, command, response, context)
    },

    addCommandResult(tabKey, commandText, response, context = null) {
      if (!tabKey) return
      const resultContext = context ?? this.captureCommandResultContext(tabKey)
      // The one who typed gets it twice: as the reply, and as everybody who watches.
      const known = response?.answer_id
        ? (this._localCommandResultsByTab[tabKey] || []).find(
            (one) => one.answerId === response.answer_id,
          )
        : null
      if (known && !(resultContext?.dispatchSeq < known._dispatchSeq)) {
        this.releaseCommandResultContext(tabKey, resultContext)
        return
      }
      const message = buildLocalCommandResultMessage({
        id: known?.id || `command_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
        commandText,
        response,
        context: resultContext,
        timestamp: new Date().toISOString(),
      })
      if (!this._localCommandResultsByTab[tabKey]) {
        this._localCommandResultsByTab[tabKey] = []
      }
      if (known) {
        const all = this._localCommandResultsByTab[tabKey]
        all.splice(all.indexOf(known), 1)
      }
      this._localCommandResultsByTab[tabKey].push(message)
      const canonical = (this.messagesByTab[tabKey] || []).filter(
        (current) => !isLocalAnswer(current),
      )
      const currentSelection = _commandResultBranchSelection(
        this.eventsByTab[tabKey],
        this.branchViewByTab[tabKey] || null,
      )
      this._setMessages(
        tabKey,
        mergeLocalCommandResults(
          canonical,
          this._localCommandResultsByTab[tabKey],
          currentSelection,
        ),
      )
      if (
        Number.isInteger(resultContext?.dispatchSeq) &&
        !Number.isInteger(message._anchorIndex) &&
        !resultContext.beforeMessageId &&
        !resultContext.beforeEventId
      ) {
        resultContext.resultAdded = true
      } else {
        this.releaseCommandResultContext(tabKey, resultContext)
      }
    },

    // ── Job timer (reactive elapsed tracking) ──

    /** Start 1s interval to tick _jobTick, making elapsed times reactive.
     *
     * Visibility-aware — while the tab is hidden the tick pauses and
     * every `getJobElapsed` subscriber stops re-rendering. A stale
     * elapsed time for a backgrounded tab is fine; what matters is
     * not burning GPU driving a reactive effect the user can't see.
     */
    _ensureJobTimer() {
      if (this._jobTimer !== null) return
      const ctrl = createVisibilityInterval(() => {
        this._jobTick++
      }, 1000)
      ctrl.start()
      this._jobTimer = ctrl
    },

    /** Stop timer if no more running jobs. */
    _checkJobTimer() {
      if (Object.keys(this.runningJobs).length === 0 && this._jobTimer !== null) {
        this._jobTimer.stop()
        this._jobTimer = null
      }
    },

    /** Get elapsed seconds for a job (reactive via _jobTick). */
    getJobElapsed(job) {
      // Reference _jobTick to make this reactive
      void this._jobTick
      if (!job?.startedAt) return ""
      const secs = Math.floor((Date.now() - job.startedAt) / 1000)
      return secs > 0 ? `${secs}s` : ""
    },

    /**
     * Unbind the store from its current live or saved instance.
     *
     * Closes transport and timers, invalidates in-flight callbacks, and
     * returns all instance-scoped view state to a neutral baseline. Does
     * not open a websocket; pair it with ``initForInstance`` to bind a
     * new live instance afterwards.
     */
    unbindFromInstance() {
      releaseRoster(this)
      this._forgetSentInputs()
      this._cleanup()
      this._instanceGeneration++
      this._instanceId = null
      this._instanceHostId = null
      this._instanceRuntimeScope = null
      this._instanceGraphId = null
      this._instanceType = null
      this._socketTab = null
      this.tabs = []
      this.messagesByTab = {}
      this.inlineUiStateByTab = {}
      this.tokenUsage = {}
      this.subagentUsageByJob = {}
      this.savedSubagentUsage = null
      this.leftUsage = []
      this.runningJobs = {}
      this.unreadCounts = {}
      this.firstUnreadByTab = {}
      this.attentionByTab = {}
      this._attentionStreamTextByTab = {}
      removeAttentionScope(scopeOfStoreId(this.$id) || "default")
      this.queuedMessagesByTab = {}
      this.questionsBesideByTab = {}
      this.waitingByTab = {}
      this.unsavedByTab = {}
      this.processingByTab = {}
      this._workByTab = {}
      this.eventsByTab = {}
      this.modelRecoveryByTab = {}
      this.outageByTab = {}
      this.silenceByTab = {}
      this.outputsWaitingByTab = {}
      this.toolArgsProgressByTab = {}
      this.toolDraftByTab = {}
      this._localCommandResultsByTab = {}
      this._pendingCommandResultContextsByTab = {}
      this._commandResultDispatchSeq = 0
      this.branchViewByTab = {}
      this.branchOperationByTab = {}
      this.branchOperationErrorByTab = {}
      this._branchResyncPendingByTab = {}
      this._streamingBranchByTab = {}
      this._pendingBranchPathByTab = {}
      this._queuedFollowUpByTab = {}
      this._historyRequestSeqByTab = {}
      this._appliedMaxEventIdByTab = {}
      this._branchRequestIdByTab = {}
      this._clearBranchResyncTimers()
      this.sessionInfo = {
        sessionId: "",
        model: "",
        llmName: "",
        agentName: "",
        configName: "",
        configRef: "",
        compactThreshold: 0,
        contextLimit: 0,
        maxContext: 0,
        contextWindow: null,
        homeNode: "_host",
      }
      this.modelByTab = {}
      this.capabilitiesByTab = {}
      this._rootSourceName = null
      const statusStore = useStatusStore(scopeOfStoreId(this.$id))
      statusStore.reset()
    },

    /** Clear instance state when leaving a route-owned chat surface. */
    resetForRouteSwitch() {
      this.unbindFromInstance()
    },

    _cleanup() {
      this.activeTab = null
      this._awaitedTab = null
      this.secondTab = null
      this._historyLoaded = false
      this._wsBuffer = []
      this._heldFramesByTab = {}
      this._historyPositionByTab = {}
      this._shownPositionByTab = {}
      this._copyShownByTab = {}
      this.branchOperationByTab = {}
      this._browsedBranchByTab = {}
      this._servedBranchByTab = {}
      this.modelRecoveryByTab = {}
      this.outageByTab = {}
      this.silenceByTab = {}
      this.outputsWaitingByTab = {}
      this.toolArgsProgressByTab = {}
      this.toolDraftByTab = {}
      this.pearlVersionsHeard = {}
      this.branchOperationErrorByTab = {}
      this._branchResyncPendingByTab = {}
      this._streamingBranchByTab = {}
      this._pendingBranchPathByTab = {}
      this._queuedFollowUpByTab = {}
      this._historyRequestSeqByTab = {}
      this._pendingCommandResultContextsByTab = {}
      this._appliedMaxEventIdByTab = {}
      this._branchRequestIdByTab = {}
      this._disposeHistoryPageControllers()
      this._clearBranchResyncTimers()
      this._cancelReconnect()
      clearTimeout(this._reviewTimer)
      this._reviewTimer = null
      this._chatHeard = false
      this.awaitsFirstConnection = false
      this._firstRead = null
      this._machineLeftTold = false
      this._helloWatchStop?.()
      this._helloWatchStop = null
      this._silenceWatchStop?.()
      this._silenceWatchStop = null
      this._socketWatch?.stop()
      this._socketWatch = null
      closeAllLiveWidgets(this)
      this._clearOwnWidgetStates()
      this._clearInlineUiTimers()
      this._comesBack = null
      this._openAgain = null
      this._autoReconnect = true
      this.wsStatus = "closed"
      if (this._ws) {
        // Null the callbacks first — otherwise onclose will fire during
        // close() and schedule a reconnect for the old instance.
        this._ws.onopen = null
        this._ws.onmessage = null
        this._ws.onclose = null
        this._ws.onerror = null
        try {
          this._ws.close()
        } catch {
          // ignore
        }
        this._ws = null
      }
      if (this._jobTimer !== null) {
        this._jobTimer.stop()
        this._jobTimer = null
      }
    },

    _saveTabs() {
      if (!this._instanceId) return
      keepTabs(this._instanceId, {
        tabs: this.tabs,
        activeTab: this.activeTab,
        ...(this.secondTab ? { secondTab: this.secondTab } : {}),
      })
    },

    /** Opens what was open last, without those who left the session since. */
    _restoreTabs(instance) {
      if (!this._instanceId) return
      const saved = keptTabs(this._instanceId)
      if (saved?.tabs?.length) {
        for (const tab of saved.tabs) {
          if (isStillThere(instance, tab)) this._addTab(tab)
        }
        if (saved.activeTab && this.tabs.includes(saved.activeTab)) {
          this.activeTab = saved.activeTab
        }
        if (this.tabs.includes(saved.secondTab)) this.secondTab = saved.secondTab
      }
    },

    // ─── Paged-history vertical slice (frontend store integration) ─────
    //
    // These actions bind a per-tab ``createHistoryPageController`` (which
    // wraps a ``createHistoryPageSource``) to this store and drive the
    // materialize/replay/render flow. Live (``terrariumAPI``) and saved
    // (``sessionAPI``) viewers use the SAME actions with a different
    // ``kind``, so one viewport coordinator serves both.

    /** Get (or create) the paged controller for ``tab``. ``kind`` is
     *  ``"live"`` (terrarium / active session) or ``"saved"`` (v1 saved
     *  session reader). A switch of kind for the same tab tears the old
     *  controller down so no cached range leaks across viewers. */
    _controllerForTab(tab, opts = {}) {
      if (!tab) return null
      const map = _historyPageMap(this)
      let controller = map.get(tab)
      const kind = opts.kind || controller?.kind || "live"
      if (
        controller &&
        (controller.kind !== kind ||
          (opts.sessionName && controller.sessionName !== opts.sessionName))
      ) {
        controller.dispose()
        map.delete(tab)
        controller = null
      }
      if (controller) return controller
      const graphId = this._instanceGraphId
      const fetchLive = (fetch, params) => {
        if (this._instanceHostId !== useHostsStore().activeHostId) {
          throw new Error("History belongs to a different host")
        }
        return fetch(graphId, tab, params)
      }
      controller = createHistoryPageController({
        kind,
        fetchPage:
          kind === "saved"
            ? (params) => sessionAPI.getHistoryPage(opts.sessionName, tab, params)
            : (params) => fetchLive(terrariumAPI.getHistoryPage, params),
        getSourceKey: () =>
          kind === "saved"
            ? `saved:${opts.sessionName}:${tab}:${this._instanceId}`
            : `live:${this._instanceGraphId}:${tab}:${this._instanceId}:${this._instanceHostId}:${useHostsStore().activeHostId}`,
        getInstanceGeneration: () => this._instanceGeneration,
        getStand: () => this._standOf(tab),
        pageSize: opts.pageSize || 400,
        fetchDetail:
          kind === "saved"
            ? (params) => sessionAPI.getHistoryDetail(opts.sessionName, tab, params)
            : (params) => fetchLive(terrariumAPI.getHistoryDetail, params),
        onChange: (state) => {
          this.historyPageByTab[tab] = { ...this.historyPageByTab[tab], ...state }
        },
        applyReplay: (records, run) => this._applyHistoryPageRecords(tab, controller, records, run),
        onResetRequired: () => this.resetHistoryPage(tab),
        // While a branch is being made, its turn has to be found in what is held.
        room: () =>
          kind === "live" && !this._branchResyncPendingByTab[tab]?.active
            ? roomFor(this, tab)
            : null,
      })
      controller.sessionName = opts.sessionName
      map.set(tab, controller)
      return controller
    },

    /** Map raw backend records for a paged stream into replay events.
     *  The events stream is already event rows; the channel stream is
     *  delivered in ``payload.messages`` and becomes ``channel_message``
     *  events preserving sender/content/ts/message_id/_history_key. */
    _projectHistoryPageRecords(records, stream) {
      if (stream !== "channel") return records
      return (records || []).map((record) =>
        record?.type === "channel_message"
          ? record
          : {
              ...record,
              type: "channel_message",
              sender: record?.sender || "",
              content: record?.content ?? "",
              channel: record?.channel || "",
              message_id: record?.message_id,
              _history_key: record?._history_key,
            },
      )
    },

    /** Render a freshly-materialized raw page range into the store. The
     *  snapshot stream is a pre-rendered message list (``_convertHistory``
     *  with paged keys); every other stream is replayed as events. */
    _setHistoryDetails(tab, records) {
      const previews = new Set(
        (records || [])
          .filter((record) => record._history_truncated && record._history_detail)
          .map((record) => record._history_key),
      )
      for (const message of (toRaw(this.messagesByTab[tab]) || []).map(toRaw)) {
        const keys = toRaw(message._historyKeys) || []
        const details = previews.size ? keys.filter((key) => previews.has(key)) : []
        if (!sameValue(message._historyDetails, details))
          reactive(message)._historyDetails = details
      }
    },

    _publishWorkSnapshot(tab, processing = this.processingByTab[tab]) {
      // Whether a creature works is not known while its machine is away.
      if (this.machineAwayAt(tab)) processing = this.processingByTab[tab] = false
      this.attentionByTab[tab] = {
        ...(this.attentionByTab[tab] || createAttentionState()),
        processing: processing === true,
        background:
          processing !== true && Object.values(this.runningJobs).some((job) => job.tab === tab),
      }
      publishAttention(scopeOfStoreId(this.$id) || "default", tab, this.attentionByTab[tab])
    },

    _applyHistoryPageRecords(
      tab,
      controller,
      records,
      { payload = {}, fetchedAt, legacy, head, older } = {},
    ) {
      if (typeof payload.saving === "boolean") this.unsavedByTab[tab] = !payload.saving
      if (head) this._copyShownByTab[tab] = _isCopy(payload)
      _endRuns(controller, records, payload)
      if (older && !legacy && this._readsOlderHistoryLive(tab)) {
        return this._prependOlderHistory(tab, controller, records, older)
      }
      const stream = controller.getState().stream
      if (!legacy && !this._historyBranchComplete(tab, stream === "events" ? records : [])) {
        this._scheduleBranchResync(tab)
        return false
      }
      if (legacy) {
        const replay = _replayEvents(
          payload.messages || [],
          payload.events || [],
          this.branchViewByTab[tab],
          tab,
        )
        this._setEvents(tab, payload.events || [])
        this._adoptInlineUiStates(tab, payload.events || [])
        const selection = replay.branchMetadata?.branchSelection || new Map()
        adoptLocalCommandResultSelections(
          this._pendingCommandResultContextsByTab[tab],
          this._localCommandResultsByTab[tab],
          selection,
        )
        this._setMessages(
          tab,
          mergeLocalCommandResults(replay.messages, this._localCommandResultsByTab[tab], selection),
        )
        if (controller.kind !== "saved")
          this._reconcileRunningJobs(tab, replay.pendingJobs, fetchedAt)
        if (controller.kind !== "saved") {
          this._readWork(tab, payload)
          this._publishWorkSnapshot(tab)
        }
        this.historyPageByTab[tab] = { ...controller.getState(), initialized: true }
        return
      }
      this.historyPageByTab[tab] = {
        ...controller.getState(),
        initialized: true,
        stale: head !== true && this.historyPageByTab[tab]?.stale === true,
      }
      // Only a head read carries a fresh processing state; an older-page
      // merge or a detail read reuses the last head payload.
      if (controller.kind === "saved") this.processingByTab[tab] = false
      else if (head === true) this._readWork(tab, payload)
      else this.processingByTab[tab] ??= false
      if (stream === "snapshot") {
        const branchSelection = new Map()
        adoptLocalCommandResultSelections(
          this._pendingCommandResultContextsByTab[tab],
          this._localCommandResultsByTab[tab],
          branchSelection,
        )
        this._setMessages(
          tab,
          mergeLocalCommandResults(
            _convertHistory(records || [], { paged: true }),
            this._localCommandResultsByTab[tab],
            branchSelection,
          ),
        )
        this._setHistoryDetails(tab, records)
        if (controller.kind !== "saved") {
          this._adoptQuestions(tab, payload.questions)
          this._reconcileRunningJobs(tab, {}, fetchedAt, payload.live_job_ids)
          this._restoreWaits(tab, payload.waits, fetchedAt)
          this._joinLiveTail(tab, payload.live)
          this._publishWorkSnapshot(tab)
        }
        return
      }
      const events = this._projectHistoryPageRecords(records || [], stream)
      if (head) this._endBranchOperation(tab, events, payload)
      this._adoptAuthoritativeBranchView(tab, payload.branch_view, events)
      const ahead = _takeAhead(controller, records, this.branchViewByTab[tab])
      const prepared =
        ahead?.prepared ?? _prepareReplayEvents(events, this.branchViewByTab[tab] || null)
      this._setEvents(tab, prepared.events)
      this._adoptInlineUiStates(tab, prepared.events)
      if (
        !this.tokenUsage[tab] ||
        this.tokenUsage[tab].partial ||
        this._branchResyncPendingByTab[tab]?.active
      ) {
        this._restoreTokenUsage(tab, prepared.events, true)
      }
      if (this.tokenUsage[tab] && !this.tokenUsage[tab].backend) {
        this.tokenUsage[tab].partial = !!(
          this.historyPageByTab[tab]?.hasOlder || this.historyPageByTab[tab]?.hasNewer
        )
      }
      const openRowId = this._rebuildMessages(
        tab,
        fetchedAt,
        prepared,
        payload.live_job_ids,
        ahead?.replay,
      )
      if (controller.kind !== "saved") {
        this._restoreWaits(tab, payload.waits, fetchedAt)
        this._joinLiveTail(tab, payload.live, openRowId)
        this.attentionByTab[tab] = restoreAttentionFromHistory(
          events,
          this.attentionByTab[tab] || createAttentionState(),
        )
        this._adoptQuestions(tab, payload.questions)
        this._publishWorkSnapshot(tab)
      }
      const maxEventId = this._maxEventId(events)
      if (maxEventId != null) this._appliedMaxEventIdByTab[tab] = maxEventId
      this._setHistoryDetails(tab, records)
      delete this._branchResyncPendingByTab[tab]
    },

    /** Join the history just shown to the live stream: the running turn's open
     *  row takes further output, and shows the text the log does not hold yet. */
    _joinLiveTail(tab, live, openRowId = null) {
      if (typeof live?.position === "number") this._historyPositionByTab[tab] = live.position
      else delete this._historyPositionByTab[tab]
      if (this.processingByTab[tab] !== true) return
      const messages = this.messagesByTab[tab]
      const last = messages?.[messages.length - 1]
      if (openRowId != null && last?.id === openRowId) last._streaming = true
      if (messages && live?.text && this._frameMatchesViewedBranch(tab, live)) {
        this._appendLiveText(messages, live.text)
      }
    },

    /** Whether the loaded history of ``tab`` reaches back to where its newest turn began. */
    historyHoldsNewestTurn(tab) {
      const page = this.historyPageByTab[tab]
      if (!page?.hasOlder || page.stream !== "events") return true
      const events = this.eventsByTab[tab] || []
      const turn = events.findLast((event) => event?.turn_index > 0)?.turn_index
      if (turn === undefined) return events.some((event) => event?.type === "processing_start")
      const start = events.findIndex(
        (event) =>
          event?.turn_index === turn &&
          ["user_input", "user_message", "processing_start"].includes(event.type),
      )
      if (start < 0) return false
      if (events[start].type !== "processing_start") return true
      return start > 0 && events[start - 1].turn_index !== turn
    },

    /** Establish the bounded newest page for ``tab``. Idempotent: the
     *  source rejects a stale continuation, and re-running just refetches
     *  the current head. */
    async initHistoryPage(tab, opts = {}) {
      if (!tab) return { applied: false }
      const kind = opts.kind || _historyPageMap(this).get(tab)?.kind || "live"
      if (kind !== "saved" && this._instanceHostId !== useHostsStore().activeHostId)
        return { applied: false }
      const controller = this._controllerForTab(tab, opts)
      return controller.initialize(undefined, opts.canApply)
    },

    /** Whether older pages for ``tab`` are added in front of a running turn. */
    _readsOlderHistoryLive(tab) {
      return this.processingByTab[tab] === true && _historyPageMap(this).get(tab)?.kind === "live"
    },

    /** Read the page before what is there, or on to the one with a record that `until` wants. */
    async prefetchOlderHistory(tab, until = null) {
      const live = this._readsOlderHistoryLive(tab)
      return (
        _historyPageMap(this).get(tab)?.prefetchOlder({ live, until }) ?? {
          discarded: false,
          cached: false,
        }
      )
    },

    /**
     * Do what putting the older page in needs and does not show, a part after each ``pause()``.
     * Without it, or when something changed since, ``materializeOlderHistory`` does it all.
     */
    async readyOlderHistory(tab, pause) {
      const controller = _historyPageMap(this).get(tab)
      const found = controller?.peekOlder()
      if (!found || found.stream === "snapshot") return
      const { records, stream, payload = {} } = found
      if (_aheads.get(controller)?.records === records) return
      const stays = () => controller.peekOlder()?.records === records
      await pause()
      if (!stays()) return
      const view = this.branchViewByTab[tab] || null
      _endRuns(controller, records, payload)
      const events = this._projectHistoryPageRecords(records, stream)
      const prepared = _prepareReplayEvents(events, view)
      await pause()
      if (!stays()) return
      const replay = _replayPreparedEvents([], prepared, tab)
      _aheads.set(controller, { records, view, prepared, replay })
      await pause()
    },

    materializeOlderHistory(tab, beforeApply) {
      const live = this._readsOlderHistoryLive(tab)
      return (
        _historyPageMap(this).get(tab)?.materializeOlder(beforeApply, { live }) ?? {
          applied: false,
        }
      )
    },

    /** Put the rows of an older page above the rows on screen, leaving those
     *  rows as live frames have made them. Returns false when the rows on
     *  screen cannot be found in the longer history. */
    _prependOlderHistory(tab, controller, records, older) {
      const existing = this.messagesByTab[tab] || []
      const stream = controller.getState().stream
      let prepared = null
      let fresh
      let openRow = null
      if (stream === "snapshot") {
        fresh = _convertHistory(records || [], { paged: true })
      } else {
        const view = this.branchViewByTab[tab] || null
        const ahead = _takeAhead(controller, records, view)
        prepared =
          ahead?.prepared ??
          _prepareReplayEvents(this._projectHistoryPageRecords(records || [], stream), view)
        const replay = ahead?.replay ?? _replayPreparedEvents([], prepared, tab)
        fresh = replay.messages
        openRow = replay.openRow
      }
      const freshIds = new Set(fresh.map((message) => message.id))
      // A line about earlier turns may stand first, and has its place among older rows.
      let anchor =
        existing.find((message) => message?._historyKeys?.length && !_isAwayNote(message)) ??
        existing.find((message) => freshIds.has(message?.id))
      let at = fresh.length
      if (anchor) {
        const keys = new Set(anchor._historyKeys || [])
        at = fresh.findIndex(
          (message) =>
            message?._historyKeys?.some((key) => keys.has(key)) || message?.id === anchor.id,
        )
        if (at < 0) return false
      } else if (openRow && fresh.at(-1) === openRow && existing[0]?._streaming) {
        // Only live output is on screen: it continues the row the log leaves open.
        anchor = existing[0]
        at = fresh.length - 1
      }
      // A turn cut by the page boundary continues upward inside its own row.
      if (anchor) _extendRowUpward(anchor, fresh[at])
      if (prepared) {
        const optimistic = (this.eventsByTab[tab] || []).filter((event) => event?._optimistic)
        this._setEvents(tab, [...prepared.events, ...optimistic])
        this._adoptOlderInlineUiStates(tab, this._projectHistoryPageRecords(older || [], stream))
        if (!this.tokenUsage[tab] || this.tokenUsage[tab].partial) {
          this._restoreTokenUsage(tab, prepared.events, true)
        }
      }
      const above = fresh.slice(0, at)
      const placed = new Set(above.filter(_isAwayNote).map((message) => message.id))
      const below = placed.size ? existing.filter(({ id }) => !placed.has(id)) : existing
      this.messagesByTab[tab] = [...above, ...below]
      this._rebuildMessageIndexes(tab)
      this.historyPageByTab[tab] = {
        ...controller.getState(),
        initialized: true,
        stale: this.historyPageByTab[tab]?.stale === true,
      }
      if (this.tokenUsage[tab] && !this.tokenUsage[tab].backend) {
        this.tokenUsage[tab].partial = !!(
          this.historyPageByTab[tab].hasOlder || this.historyPageByTab[tab].hasNewer
        )
      }
      this._setHistoryDetails(tab, records)
      return true
    },

    async loadHistoryRecord(tab, key) {
      return _historyPageMap(this).get(tab)?.loadRecord(key) ?? { applied: false }
    },

    /** Refresh the newest side of the paged range (no older-range change). */
    async refreshHistoryHead(tab, opts = {}) {
      if (!tab) return { applied: false }
      const kind = opts.kind || _historyPageMap(this).get(tab)?.kind || "live"
      if (kind !== "saved" && this._instanceHostId !== useHostsStore().activeHostId)
        return { applied: false }
      const controller = this._controllerForTab(tab, opts)
      return controller.refreshHead(opts.canApply)
    },

    /** Drop the paged controller for ``tab`` (clears its cached raw range
     *  and invalidates in-flight requests). */
    resetHistoryPage(tab) {
      const controller = _historyPageMap(this).get(tab)
      if (controller) controller.reset()
      if (this.historyPageByTab[tab]) this.historyPageByTab[tab].initialized = false
    },

    /** Release branch ownership and resync state for a closed tab. */
    _endTabLifetime(tab) {
      if (!tab) return
      delete this._branchRequestIdByTab[tab]
      if (this._branchResyncTimers[tab]) {
        clearTimeout(this._branchResyncTimers[tab])
        delete this._branchResyncTimers[tab]
      }
      delete this.branchOperationByTab[tab]
      delete this.branchOperationErrorByTab[tab]
      delete this._branchResyncPendingByTab[tab]
      delete this._pendingBranchPathByTab[tab]
    },

    /** Dispose the paged controller for ``tab`` (cached pages, in-flight fences). */
    _dropHistoryController(tab) {
      const map = _historyPageControllers.get(_storeKey(this))
      const controller = map?.get(tab)
      if (!controller) return
      controller.dispose()
      map.delete(tab)
      delete this.historyPageByTab[tab]
    },

    /** Dispose every paged controller for this store. */
    _disposeHistoryPageControllers() {
      const map = _historyPageControllers.get(_storeKey(this))
      if (!map) return
      for (const controller of map.values()) controller.dispose()
      map.clear()
      this.historyPageByTab = {}
    },
  },
}

// ── Per-scope Pinia factory ────────────────────────────────────────
//
// Each unique scope (creature_id / terrarium_id, or the literal
// "default" for the v1 singleton path) gets its own Pinia store
// instance. The factory caches the ``defineStore`` result so the
// SAME use-fn is returned for the SAME scope on every call — Pinia
// then handles instance reuse internally.

const _chatStoreFactories = new Map()

function _factoryFor(scope) {
  const key = scope || "default"
  let useFn = _chatStoreFactories.get(key)
  if (!useFn) {
    useFn = defineStore(`chat:${key}`, _chatStoreOptions)
    _chatStoreFactories.set(key, useFn)
    if (scope) {
      // When the macro shell tabs store closes the last tab carrying
      // this scope, free the chat store + its WS. The default scope
      // ("default") lives forever — v1 never explicitly disposes.
      registerScopeDisposer(scope, (pinia) => {
        try {
          removeAttentionScope(scope)
          releaseRoster(useFn(pinia), pinia)
          useFn(pinia)._forgetSentInputs()
          useFn(pinia)._cleanup?.()
          disposeScopeStore(useFn(pinia), pinia)
        } catch {
          /* swallow — disposer must not throw */
        }
        _chatStoreFactories.delete(key)
      })
    }
  }
  return useFn
}

/**
 * Resolve the active chat store for the call site.
 *
 * - Explicit ``scope`` argument → that-scoped store. Useful for
 *   programmatic / test access.
 * - Inside a Vue setup with a ``provideScope`` ancestor (the v2
 *   macro shell's ``AttachTab``) → the per-attach store.
 * - Anywhere else → the legacy singleton "default" store, so the v1
 *   page-routed flow and helper composables that run outside a Vue
 *   setup keep working unchanged.
 */
export function useChatStore(scope) {
  if (scope !== undefined) return _factoryFor(scope)()
  if (getCurrentInstance()) {
    return _factoryFor(injectScope())()
  }
  return _factoryFor(null)()
}
giveChatStores(useChatStore)
