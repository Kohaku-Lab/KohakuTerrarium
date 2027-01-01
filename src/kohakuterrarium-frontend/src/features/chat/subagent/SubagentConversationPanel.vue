<template>
  <div :class="['rounded overflow-hidden bg-taaffeite/6 dark:bg-taaffeite/10 border border-taaffeite/20 dark:border-taaffeite/25 flex flex-col gap-2 p-2 min-w-0', fill ? 'h-full min-h-0' : '']">
    <div v-if="showBack" class="shrink-0">
      <button data-test="subagent-back" class="kt-text-caption text-warm-500 hover:text-warm-700 dark:hover:text-warm-300" @click="$emit('back')">← {{ t("common.back") }}</button>
    </div>
    <div v-if="stage === 'selector' && candidates.length" :class="['flex flex-col gap-2', fill ? 'flex-1 min-h-0 overflow-y-auto' : '']">
      <div class="kt-text-caption text-warm-500">{{ t("chat.subagent.chooseRun") }}</div>
      <button v-for="candidate in candidates" :key="`${candidate.member_sid || ''}:${candidate.parent}:${candidate.name}:${candidate.run}`" type="button" :disabled="loading" :data-test="`subagent-run-${candidate.run}`" class="rounded border border-iolite/20 bg-iolite/5 p-2 text-left hover:bg-iolite/10 disabled:opacity-50 disabled:cursor-not-allowed" @click.stop="selectCandidate(candidate)">
        <div class="flex items-center gap-2 kt-text-micro font-mono text-warm-500">
          <span>{{ candidate.parent }} / {{ candidate.name }} / {{ t("chat.subagent.run", { run: candidate.run }) }}</span>
          <span v-if="candidate.success === true" class="text-sage">{{ t("chat.subagent.success") }}</span>
          <span v-else-if="candidate.success === false" class="text-coral">{{ t("chat.subagent.error") }}</span>
          <span v-if="candidate.source" class="ml-auto">{{ candidate.source }}</span>
        </div>
        <div v-if="candidate.task" class="mt-1 kt-text-caption text-warm-700 dark:text-warm-300">{{ candidate.task }}</div>
        <div v-if="candidate.output_preview" class="mt-1 kt-text-micro text-warm-500 line-clamp-2">{{ plainLine(candidate.output_preview) }}</div>
        <div v-if="candidate.ts" class="mt-1 kt-text-micro text-warm-400">{{ formatTimestamp(candidate.ts) }}</div>
      </button>
    </div>
    <div v-else-if="loading && !blocks.length" class="kt-text-caption text-warm-400">{{ t("common.loading") }}</div>
    <div v-else-if="stage === 'selector'" class="kt-text-caption text-warm-400 italic">{{ t("chat.subagent.empty") }}</div>
    <div v-else-if="error && away" class="kt-text-caption text-warm-500">{{ t("machine.away", { machine: away }) }}</div>
    <div v-else-if="error" class="kt-text-caption text-coral">{{ error }}</div>
    <template v-else>
      <div v-if="selectorAvailable" class="shrink-0">
        <button data-test="subagent-back-to-runs" class="kt-text-caption text-iolite hover:underline" @click.stop="backToRuns">← {{ t("chat.subagent.backToRuns") }}</button>
      </div>
      <div v-if="isSideThread && meta.source" data-test="side-provenance" class="kt-text-caption text-warm-500">{{ t("chat.side.captured", { turn: meta.source.turn_index ?? "—", branch: meta.source.branch_id ?? "—" }) }}</div>
      <div v-if="isSideThread" class="shrink-0 flex items-center gap-2 kt-text-caption text-warm-500">
        <button v-if="inheritedCount > 0" data-test="side-context" class="text-iolite dark:text-iolite-light hover:underline" :aria-expanded="showInherited" @click="showInherited = !showInherited">{{ showInherited ? t("chat.side.hideInherited") : t("chat.side.showInherited") }} ({{ inheritedCount }})</button>
        <button v-if="sideWorks" data-test="side-stop" class="ml-auto rounded px-3 py-2 text-coral bg-coral/10 disabled:opacity-50" :disabled="sending" @click="stopSideThread">{{ t("chat.side.stop") }}</button>
      </div>
      <div v-if="actionError" role="alert" class="kt-text-caption text-coral">{{ actionError }}</div>
      <div data-test="subagent-messages" :class="['flex flex-col gap-2 min-w-0', fill ? 'flex-1 min-h-0 overflow-y-auto' : 'max-h-72 overflow-y-auto']">
        <div v-for="(item, i) in blocks" :key="i" class="min-w-0">
          <template v-if="item.kind === 'system'">
            <button class="w-full flex items-center gap-1.5 text-left kt-text-micro text-warm-400 hover:text-warm-500" @click.stop="toggleSystem(i)">
              <span class="i-carbon-chevron-right kt-text-micro transition-transform shrink-0" :class="{ 'rotate-90': expandedSystem.has(i) }" />
              <span class="font-mono">{{ t("chat.subagent.system") }}</span>
              <span class="italic">{{ t("chat.subagent.promptSize", { count: item.text.length }) }}</span>
            </button>
            <pre v-if="expandedSystem.has(i)" class="mt-1 font-mono whitespace-pre-wrap break-all max-h-40 overflow-y-auto bg-warm-100/70 dark:bg-warm-900/50 rounded px-2 py-1 kt-text-micro text-warm-500">{{ item.text }}</pre>
          </template>

          <div v-else-if="item.kind === 'user'" class="ml-auto max-w-[85%] rounded-lg bg-warm-100 dark:bg-warm-800/80 border border-warm-200/60 dark:border-warm-700/60 px-2.5 py-1.5 min-w-0">
            <div v-if="item.by" class="kt-text-micro text-warm-500 mb-0.5 [overflow-wrap:anywhere]" data-test="said-by">{{ { creature: speaker || parent, user: t("chat.you"), kt: "KT" }[item.by] }}</div>
            <ConversationMessage :message="item.message" :render-text="renderText" bare />
          </div>

          <div v-else class="max-w-[92%] min-w-0">
            <div class="kt-text-micro text-warm-500 mb-0.5 [overflow-wrap:anywhere]" data-test="said-by">{{ (isSideThread ? speaker || parent : name) || t("chat.subagent.assistant") }}</div>
            <ConversationMessage :message="item.message" :render-text="renderText" bare />
          </div>
        </div>
        <div v-if="!blocks.length" class="kt-text-caption text-warm-400 italic">{{ t("chat.subagent.empty") }}</div>
        <div v-if="sideFailure" role="alert" data-test="side-failure" class="kt-text-caption text-coral whitespace-pre-line">{{ sideFailure }}</div>
        <div v-if="mayGoOn" class="flex justify-end">
          <KButton size="sm" variant="primary" data-test="side-more" :disabled="sending" @click="goOn">{{ t("chat.stopped.goOn", { more: meta.stop_parts.more }) }}</KButton>
        </div>
      </div>
      <div v-if="canReceive" class="shrink-0 flex items-end gap-2 pt-2 border-t border-taaffeite/15 dark:border-taaffeite/20">
        <AnswerField v-model="sendText" :aria-label="t(isSideThread ? 'chat.side.placeholder' : 'chat.subagent.placeholder')" :placeholder="t(isSideThread ? 'chat.side.placeholder' : 'chat.subagent.placeholder')" class="flex-1 min-w-0" @send="submitSend" />
        <el-button type="primary" :disabled="sending || !sendText.trim()" data-test="subagent-send" @click.stop="submitSend">{{ t("chat.subagent.send") }}</el-button>
      </div>
      <div v-else class="kt-text-micro text-warm-400 italic">{{ t("chat.subagent.readOnly") }}</div>
    </template>
    <div v-if="sideProcessing" data-test="side-processing" class="kt-transcript-processing shrink-0" role="status">
      <span class="kt-transcript-processing__dot" aria-hidden="true" />
      <span class="kt-transcript-processing__label">{{ t("chat.processing") }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed, h, onMounted, onUnmounted, ref, watch } from "vue"
import { ElButton } from "element-plus"

import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"
import { sessionAPI, terrariumAPI } from "@/platform/api/api"
import { errorText } from "@/features/chat/message/refused/messageError"
import { extractReasoning, mergeReasoningSegments } from "@/features/chat/message/thoughts/chatReasoning"
import { dateText } from "@/platform/time/dateText"
import { plainLine } from "@/state/message/plainText"
import { useI18n } from "@/platform/i18n/i18n"

import KButton from "@/design/ActionButton.vue"
import AnswerField from "@/features/questions/AnswerField.vue"
import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { pageOrigin } from "@/platform/hosts/pageOrigin"
import AssistantText from "@/features/chat/message/row/AssistantText.vue"
import ConversationMessage from "@/features/chat/message/row/ConversationMessage.js"
import { runWriters } from "@/features/chat/subagent/runWriters"
import { provideToldBy } from "@/features/chat/subagent/toldBy"
import { provideCallsOf } from "@/features/chat/tools/useWholeCall"
import "@/features/chat/message/row/chat-transcript-section.css"

const props = defineProps({
  sessionId: { type: String, required: true },
  parent: { type: String, required: true },
  // What the creature is called on screen that gave the task, or that the user talks to beside the chat.
  speaker: { type: String, default: "" },
  jobId: { type: String, default: "" },
  name: { type: String, default: "" },
  run: { type: [String, Number], default: null },
  live: { type: Boolean, default: false },
  status: { type: String, default: "" },
  // The machine that has the run, while it is not connected.
  away: { type: String, default: "" },
  depth: { type: Number, default: 0 },
  fill: { type: Boolean, default: false },
  showBack: { type: Boolean, default: false },
  sideConversation: { type: Boolean, default: false },
})

const emit = defineEmits(["back", "metadata"])

const { t } = useI18n()
const markdownOrigin = pageOrigin()
provideToldBy(() => props.name)
provideCallsOf(() => ({ live: props.live, session: props.sessionId, agent: props.parent, job: props.jobId }))

function renderText(content, breaks = false, options = null) {
  if (options?.assistant) {
    return h(AssistantText, { content, breaks, origin: markdownOrigin, streaming: options.streaming === true, sayBlocked: t("chat.inlineUi.sendMainChatOnly") })
  }
  return h(MarkdownRenderer, { content, breaks, origin: markdownOrigin })
}

const loading = ref(false)
const error = ref("")
const messages = ref([])
const meta = ref({})
const showInherited = ref(false)
const actionError = ref("")
const isSideThread = computed(() => props.sideConversation || meta.value.audience === "user")
const followupPhase = ref("")
const sideWorks = computed(() => isSideThread.value && props.live && (!!followupPhase.value || (meta.value.status || props.status) === "running"))
const sideProcessing = computed(() => sideWorks.value && !error.value)
/** Whether the money limit ended the last question, which can go on beyond it. */
const mayGoOn = computed(() => isSideThread.value && props.live && !followupPhase.value && meta.value.way_on === "more")
/** Why the last question of a side conversation got no answer, unless the user stopped it. */
const sideFailure = computed(() => {
  const { status, error: content, stop_parts: stopParts } = meta.value
  if (!isSideThread.value || followupPhase.value || status !== "error" || !content) return ""
  return errorText(t, { content, stopParts }, content)
})
let sideActionRevision = 0
const inheritedCount = computed(() => {
  const count = meta.value.inherited_message_count
  return Number.isInteger(count) && count >= 0 ? count : null
})
const visibleMessages = computed(() => {
  if (!isSideThread.value) return messages.value
  if (inheritedCount.value == null) return []
  const visible = showInherited.value ? messages.value : messages.value.slice(inheritedCount.value)
  return visible.filter((message) => !messageText(message).startsWith("[Private context fork instructions]\n"))
})
const candidates = ref([])
const canReceive = ref(false)
const sendText = ref("")
const sending = ref(false)
const expandedSystem = ref(new Set())
const stage = ref("conversation")
const selectorAvailable = ref(false)
let timer = null
// Out-of-order guard: only the newest target/request may mutate state,
// and nothing may mutate after the panel is destroyed.
let requestGeneration = 0
let disposed = false

function backToRuns() {
  stage.value = "selector"
  if (!candidates.value.length) {
    const generation = ++requestGeneration
    loadCandidates().catch(() => {
      if (!disposed && generation === requestGeneration) {
        error.value = t("chat.subagent.unavailable")
      }
    })
  }
}

function messageText(message) {
  if (typeof message?.content === "string") return message.content
  if (!Array.isArray(message?.content)) return ""
  return message.content
    .filter((part) => part?.type === "text")
    .map((part) => part.text || "")
    .join("\n")
}

function contentParts(message) {
  return Array.isArray(message?.content) ? message.content : []
}

function parseArgs(raw) {
  if (!raw) return {}
  if (typeof raw !== "string") return raw
  try {
    return JSON.parse(raw)
  } catch {
    return { raw }
  }
}

// Turn one raw conversation message into the render-message shape the shared
// ConversationMessage consumes, so sub-agent transcripts render through the
// same leaf as the main chat instead of a reduced native fallback.
function assistantRenderMessage(message, resultById, index) {
  const callById = new Map()
  const tools = (message?.tool_calls || []).map((call, callIndex) => {
    const tool = {
      type: "tool",
      id: call.id || `sa_${index}_${callIndex}`,
      name: call.function?.name || "tool",
      kind: "tool",
      args: parseArgs(call.function?.arguments),
      status: "done",
      result: call.id != null ? resultById[call.id] || "" : "",
      children: [],
    }
    if (call.id != null) callById.set(call.id, tool)
    return tool
  })

  const segments = Array.isArray(message?._kt_assistant_segments) ? mergeReasoningSegments(message._kt_assistant_segments) : []
  const content = messageText(message)
  const parts = []
  const placed = new Set()
  for (const segment of segments) {
    if (!segment || typeof segment !== "object") continue
    if (segment.type === "reasoning") {
      const part = {
        type: "reasoning",
        id: `sa_${index}_r${parts.length}`,
        source: segment.source || "reasoning",
        text: segment.text || "",
      }
      if (segment.signature) part.signature = segment.signature
      parts.push(part)
    } else if (segment.type === "text" && segment.text) {
      parts.push({ type: "text", id: `sa_${index}_c${parts.length}`, content: segment.text })
    } else if (segment.type === "tool_call_ref" && callById.has(segment.call_id)) {
      const tool = callById.get(segment.call_id)
      placed.add(tool.id)
      parts.push(tool)
    }
  }
  if (!segments.length) {
    // Pre-segment transcripts keep provider reasoning in extra fields only.
    for (const entry of extractReasoning(message)) {
      parts.push({
        type: "reasoning",
        id: `sa_${index}_r${parts.length}`,
        source: entry.label,
        text: entry.text,
      })
    }
    if (content) parts.push({ type: "text", id: `sa_${index}_c${parts.length}`, content })
  }
  // Segments can under-report calls: ``as_list`` drops a ref whose ``call_id``
  // never resolved, while the call itself still lands in ``tool_calls``.
  for (const tool of tools) {
    if (!placed.has(tool.id)) parts.push(tool)
  }
  for (const part of contentParts(message)) {
    if (part.type === "image_url") {
      parts.push({
        type: "image_url",
        id: `sa_${index}_img${parts.length}`,
        image_url: part.image_url,
        meta: part.meta,
      })
    }
  }
  return { role: "assistant", content, parts }
}

const blocks = computed(() => {
  const resultById = {}
  for (const message of visibleMessages.value) {
    if (message?.role === "tool" && message.tool_call_id != null) {
      resultById[message.tool_call_id] = messageText(message)
    }
  }
  const items = []
  const writerOf = runWriters(messages.value, { ...meta.value, ...(isSideThread.value && { audience: "user" }) })
  visibleMessages.value.forEach((message, messageIndex) => {
    if (message?.role === "tool") return
    if (message?.role === "system") {
      items.push({ kind: "system", text: messageText(message) })
      return
    }
    if (message?.role === "user") {
      const parts = contentParts(message)
      items.push({
        kind: "user",
        by: writerOf(message),
        message: {
          role: "user",
          content: messageText(message),
          contentParts: parts.length ? parts : undefined,
        },
      })
      return
    }
    items.push({
      kind: "assistant",
      message: assistantRenderMessage(message, resultById, messageIndex),
    })
  })
  return items
})

function toggleSystem(index) {
  const next = new Set(expandedSystem.value)
  if (next.has(index)) next.delete(index)
  else next.add(index)
  expandedSystem.value = next
}

function identifier() {
  if (props.jobId) return { jobId: props.jobId, ...(props.name ? { name: props.name } : {}) }
  const result = { name: props.name }
  if (props.run != null) result.run = props.run
  return result
}

function formatTimestamp(value) {
  const millis = Number(value) < 10_000_000_000 ? Number(value) * 1000 : Number(value)
  const date = new Date(millis)
  return Number.isNaN(date.getTime()) ? String(value) : dateText(date)
}

async function loadCandidates() {
  const generation = requestGeneration
  const data = await sessionAPI.listSubagents(props.sessionId, {
    ...(props.parent ? { parent: props.parent } : {}),
    ...(props.jobId ? { jobId: props.jobId } : {}),
    ...(props.name ? { name: props.name } : {}),
  })
  if (disposed || generation !== requestGeneration) return
  const runs = data.runs || []
  candidates.value = runs.some((candidate) => candidate.member_sid) ? [] : runs
  if (candidates.value.length) {
    selectorAvailable.value = true
    stage.value = "selector"
  }
}

async function selectCandidate(candidate) {
  if (loading.value) return
  const generation = ++requestGeneration
  loading.value = true
  error.value = ""
  expandedSystem.value = new Set()
  try {
    const data = await sessionAPI.getSubagentConversation(props.sessionId, {
      parent: candidate.parent,
      name: candidate.name,
      run: candidate.run,
    })
    if (disposed || generation !== requestGeneration) return
    meta.value = data.meta || {}
    messages.value = data.messages || []
    canReceive.value = false
    stage.value = "conversation"
  } catch (err) {
    if (disposed || generation !== requestGeneration) return
    error.value = err?.response?.data?.detail || t("chat.subagent.unavailable")
  } finally {
    if (!disposed && generation === requestGeneration) loading.value = false
  }
}

// Single-flight conversation reads, keyed to the panel's request generation.
//
// Why generation-aware rather than one global promise chain: when the target
// changes (the props watcher) or the panel unmounts, the previous
// generation's read may still be in flight. A single chain would make the new
// target's read wait behind that abandoned read, so the panel would sit on its
// spinner until the old request settles — or forever, if it never does. A read
// is therefore only ever serialized behind another read of the SAME generation.
//
// Within one generation at most one read is outstanding. A silent poll tick
// that overlaps an in-flight read is coalesced into it (the visibility poller
// also skips its own pending tick). A NON-silent refresh — the mount/target
// load, or the post-send refresh — is never dropped: it is held in a single
// pending slot and issued as a fresh read once the in-flight read settles, so
// it observes the state produced by the change that requested it. At most one
// pending refresh is retained (a bounded slot, not an unbounded queue).
let inflight = null // { generation, promise }
let pendingRefresh = null // { generation, opts, promise, resolve, reject }

function deferred() {
  let resolve
  let reject
  const promise = new Promise((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

function startRead(generation, opts) {
  // Issue synchronously so an idle panel's first read (including the poller's
  // visibility catch-up tick) is not pushed a microtask later.
  const promise = Promise.resolve(doLoadConversation(opts))
  const entry = { generation, promise }
  inflight = entry
  const clear = () => {
    if (inflight === entry) inflight = null
  }
  promise.then(clear, clear)
  return promise
}

function flushPendingRefresh() {
  const pending = pendingRefresh
  pendingRefresh = null
  if (!pending) return
  if (disposed || pending.generation !== requestGeneration) {
    // Superseded by a newer target or a dispose: the newer load (or nothing)
    // owns the next read, so this refresh must not fire late.
    pending.resolve()
    return
  }
  // Re-enter the single-flight entry point so the same-generation rules still
  // apply (a poll tick may have started the next read meanwhile).
  loadConversation(pending.opts).then(pending.resolve, pending.reject)
}

function loadConversation(opts = {}) {
  if (disposed) return Promise.resolve()
  const generation = requestGeneration
  if (inflight && inflight.generation === generation) {
    // A poll tick overlapping an in-flight read is skipped, matching the
    // poller's own back-pressure — it must not fork a second request.
    if (opts.silent) return inflight.promise
    // A user-initiated refresh cannot be served by a read that began before
    // the change it is refreshing for; hold one pending read that starts once
    // the in-flight read settles. Repeated refreshes collapse into it.
    if (!pendingRefresh) {
      pendingRefresh = { generation, opts, ...deferred() }
      inflight.promise.then(flushPendingRefresh, flushPendingRefresh)
    }
    return pendingRefresh.promise
  }
  return startRead(generation, opts)
}

async function doLoadConversation({ silent = false } = {}) {
  if (!props.sessionId || !props.parent) {
    if (!silent) error.value = t("chat.subagent.unavailable")
    return
  }
  const generation = requestGeneration
  const actionRevision = sideActionRevision
  const settlesFollowup = followupPhase.value !== "sending"
  if (!silent) loading.value = true
  if (!silent || !isSideThread.value) error.value = ""
  candidates.value = []
  selectorAvailable.value = false
  try {
    const ident = identifier()
    const data = props.live
      ? await terrariumAPI.getSubagentConversation(props.sessionId, props.parent, ident)
      : await sessionAPI.getSubagentConversation(props.sessionId, {
          parent: props.parent,
          ...ident,
        })
    if (disposed || generation !== requestGeneration) return
    error.value = ""
    const nextMeta = data.meta || {}
    if (isSideThread.value && (actionRevision !== sideActionRevision || !settlesFollowup)) {
      meta.value = { ...nextMeta, status: meta.value.status }
    } else {
      meta.value = nextMeta
      followupPhase.value = ""
    }
    if (isSideThread.value) emit("metadata", { sessionId: props.sessionId, parent: props.parent, jobId: props.jobId, meta: meta.value })
    messages.value = data.messages || []
    canReceive.value = props.live && !!data.can_receive
    stage.value = "conversation"
  } catch (err) {
    if (silent || disposed || generation !== requestGeneration) return
    followupPhase.value = ""
    messages.value = []
    canReceive.value = false
    if (!props.live && err?.response?.status === 409) {
      try {
        await loadCandidates()
        if (candidates.value.length) return
      } catch {
        candidates.value = []
      }
    }
    if (disposed || generation !== requestGeneration) return
    error.value = err?.response?.data?.detail || t("chat.subagent.unavailable")
  } finally {
    if (!disposed && generation === requestGeneration && !silent) loading.value = false
  }
}

async function runSideCommand(args) {
  const result = await terrariumAPI.executeCreatureCommand(props.sessionId, props.parent, "btw", args)
  if (result?.error) throw new Error(result.error)
}

/** Has the creature or the side conversation work on with `ask()`, and shows what became of it. */
async function followUp(ask, taken = () => {}) {
  const generation = requestGeneration
  sending.value = true
  actionError.value = ""
  if (isSideThread.value) {
    sideActionRevision += 1
    followupPhase.value = "sending"
  }
  try {
    await ask()
    if (disposed || generation !== requestGeneration) return
    taken()
    if (isSideThread.value) followupPhase.value = "refreshing"
    await loadConversation()
  } catch (err) {
    if (!disposed && generation === requestGeneration) {
      followupPhase.value = ""
      actionError.value = err?.response?.data?.detail || err?.message || t("chat.subagent.sendFailed")
    }
  } finally {
    if (!disposed && generation === requestGeneration) sending.value = false
  }
}

async function submitSend() {
  const typed = sendText.value
  const content = typed.trim()
  if (!content || sending.value || !props.live || !canReceive.value) return
  const ask = isSideThread.value ? () => runSideCommand(`--continue ${props.jobId} ${content}`) : () => terrariumAPI.sendSubagentMessage(props.sessionId, props.parent, props.name, content, props.jobId)
  await followUp(ask, () => {
    if (sendText.value.startsWith(typed)) sendText.value = sendText.value.slice(typed.length).trimStart()
  })
}

const goOn = () => sending.value || followUp(() => runSideCommand(`--more ${props.jobId}`))

async function stopSideThread() {
  if (sending.value || !props.live || !props.jobId) return
  const generation = requestGeneration
  sending.value = true
  actionError.value = ""
  try {
    await runSideCommand(`--stop ${props.jobId}`)
    if (!disposed && generation === requestGeneration) {
      sideActionRevision += 1
      followupPhase.value = ""
      meta.value = { ...meta.value, status: "cancelled" }
      await loadConversation()
    }
  } catch (err) {
    if (!disposed && generation === requestGeneration) actionError.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    if (!disposed && generation === requestGeneration) sending.value = false
  }
}

function isLive() {
  return isSideThread.value || props.status === "running" || canReceive.value
}

function stopPolling() {
  if (timer) timer.stop()
  timer = null
}

function startPolling() {
  if (timer || !props.live || !isLive()) return
  timer = createVisibilityInterval(() => {
    if (!isLive()) {
      stopPolling()
      return
    }
    // Returning the promise lets the interval skip ticks while a slow
    // conversation read is in flight: this is the hottest poll in the
    // app (1.5 s) and every request reopens the session store.
    return loadConversation({ silent: true })
  }, 1500)
  timer.start()
}

watch(
  () => props.status,
  (status, previous) => {
    if (previous === "running" && status !== "running") loadConversation({ silent: true })
    if (status === "running") startPolling()
  },
)

watch(
  () => props.away,
  (machine) => !machine && error.value && loadConversation(),
)

watch([() => props.sessionId, () => props.parent, () => props.jobId, () => props.name], () => {
  stopPolling()
  requestGeneration += 1
  messages.value = []
  meta.value = {}
  followupPhase.value = ""
  sideActionRevision += 1
  showInherited.value = false
  actionError.value = ""
  sending.value = false
  canReceive.value = false
  candidates.value = []
  error.value = ""
  sendText.value = ""
  selectorAvailable.value = false
  stage.value = "conversation"
  expandedSystem.value = new Set()
  loadConversation().then(() => {
    if (!disposed) startPolling()
  })
})

onMounted(async () => {
  await loadConversation()
  if (!disposed) startPolling()
})
onUnmounted(() => {
  disposed = true
  stopPolling()
  // Release anyone awaiting a queued refresh: it must never run after dispose.
  if (pendingRefresh) {
    const pending = pendingRefresh
    pendingRefresh = null
    pending.resolve()
  }
})
</script>
