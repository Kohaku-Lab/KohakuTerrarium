<template>
  <div v-if="event" class="flex flex-col gap-3 kt-text-caption h-full min-h-0 overflow-hidden">
    <!-- Header: type + time + duration -->
    <div class="shrink-0 flex flex-col gap-1.5 pb-2 border-b border-warm-200 dark:border-warm-700">
      <div class="flex items-center gap-2">
        <span class="i-carbon-circle-dash" :class="iconClass" />
        <span class="font-mono font-medium" :class="typeClass">{{ event.type }}</span>
        <span v-if="event.event_id != null" class="font-mono kt-text-micro text-warm-400 ml-auto">#{{ event.event_id }}</span>
      </div>
      <div class="flex items-center gap-3 kt-text-caption text-warm-500">
        <span v-if="event.ts" class="font-mono">{{ formatTime(event.ts) }}</span>
        <span v-if="event.turn_index != null">{{ t("sessionViewer.turn", { n: event.turn_index }) }}</span>
        <span v-if="durationMs != null" class="font-mono">⏱ {{ formatDuration(durationMs) }}</span>
      </div>
    </div>

    <!-- Sub-agent navigation -->
    <div v-if="subagentRef" class="shrink-0 card p-2 flex items-center gap-2 bg-iolite/5 border-iolite/20">
      <div class="i-carbon-bot text-iolite" />
      <div class="flex flex-col flex-1 min-w-0">
        <div class="kt-text-micro text-warm-400 uppercase tracking-wider">{{ t("sessionViewer.tree.attached") }}</div>
        <div class="font-mono text-warm-700 dark:text-warm-300 truncate">{{ subagentRef.label }}</div>
      </div>
      <button :disabled="!subagentRef.ready" data-test="subagent-open-conversation" :title="subagentRef.ready ? '' : t('sessionViewer.detail.conversationPending')" class="kt-text-caption px-2 py-1 rounded border border-iolite/40 text-iolite hover:bg-iolite/10 disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:bg-transparent shrink-0" @click="subagentRef.ready && $emit('open-conversation', subagentRef)">{{ t("sessionViewer.detail.openSubagentConversation") }}</button>
    </div>

    <!-- Primary content (text-y fields) -->
    <div v-if="primaryText" class="shrink-0 flex flex-col gap-1">
      <div class="kt-text-micro uppercase tracking-wider text-warm-400">{{ t("sessionViewer.detail.content") }}</div>
      <div class="font-mono text-warm-700 dark:text-warm-300 whitespace-pre-wrap break-words bg-warm-50 dark:bg-warm-800 rounded p-2 max-h-48 overflow-y-auto">{{ primaryText }}</div>
    </div>

    <!-- Image artifact preview (single-image legacy fields) -->
    <div v-if="imageUrl" class="shrink-0 flex flex-col gap-1">
      <div class="kt-text-micro uppercase tracking-wider text-warm-400">{{ t("sessionViewer.detail.image") }}</div>
      <img :src="imageUrl" class="max-h-64 object-contain rounded border border-warm-200 dark:border-warm-700" :alt="t('sessionViewer.detail.image')" />
    </div>

    <!-- Multi-modal images parsed out of structured content -->
    <div v-if="contentImages.length" class="shrink-0 flex flex-col gap-1">
      <div class="kt-text-micro uppercase tracking-wider text-warm-400">{{ t("sessionViewer.detail.image") }} ({{ contentImages.length }})</div>
      <div class="flex flex-wrap gap-2">
        <img v-for="(url, i) in contentImages" :key="i" :src="url" class="max-h-32 object-contain rounded border border-warm-200 dark:border-warm-700" :alt="`${t('sessionViewer.detail.image')} ${i + 1}`" />
      </div>
    </div>

    <!-- Token usage breakdown -->
    <div v-if="tokens" class="shrink-0 flex flex-col gap-1">
      <div class="kt-text-micro uppercase tracking-wider text-warm-400">{{ t("sessionViewer.detail.tokens") }}</div>
      <div class="grid grid-cols-2 tight:grid-cols-1 gap-2 font-mono">
        <div v-if="tokens.in != null">
          <span class="text-warm-400">{{ t("common.in") }}:</span> {{ tokens.in }}
        </div>
        <div v-if="tokens.out != null">
          <span class="text-warm-400">{{ t("common.completion") }}:</span> {{ tokens.out }}
        </div>
        <div v-if="tokens.cached != null">
          <span class="text-warm-400">{{ t("common.cached") }}:</span> {{ tokens.cached }}
        </div>
        <div v-if="tokens.total != null">
          <span class="text-warm-400">{{ t("sessionViewer.detail.tokensTotal") }}:</span> {{ tokens.total }}
        </div>
      </div>
    </div>

    <!-- Ordered reasoning segments -->
    <div v-if="reasoningSegments.length" class="shrink-0 flex flex-col gap-1">
      <div class="kt-text-micro uppercase tracking-wider text-warm-400">{{ t("sessionViewer.detail.reasoning") }}</div>
      <div class="flex flex-col gap-2">
        <details v-for="(segment, i) in reasoningSegments" :key="i" class="rounded border border-iolite/20 bg-iolite/5 p-2">
          <summary class="kt-text-caption text-iolite cursor-pointer select-none">
            {{ segment.source || t("sessionViewer.type.reasoning") }}<span v-if="segment.signature" class="text-warm-400"> · {{ t("sessionViewer.detail.signed") }}</span>
          </summary>
          <pre class="mt-2 kt-text-caption font-mono text-warm-700 dark:text-warm-300 whitespace-pre-wrap break-words max-h-48 overflow-y-auto">{{ reasoningSegmentText(segment) }}</pre>
        </details>
      </div>
    </div>

    <!-- Raw JSON (full) -->
    <div class="flex-1 min-h-0 flex flex-col gap-1 overflow-hidden">
      <div class="kt-text-micro uppercase tracking-wider text-warm-400 shrink-0">{{ t("sessionViewer.detail.rawJson") }}</div>
      <pre class="flex-1 min-h-0 font-mono kt-text-caption text-warm-700 dark:text-warm-300 whitespace-pre-wrap break-words bg-warm-50 dark:bg-warm-800 rounded p-2 overflow-auto">{{ rawJson }}</pre>
    </div>
  </div>
  <div v-else class="text-secondary kt-text-body p-4 text-center">{{ t("sessionViewer.detail.empty") }}</div>
</template>

<script setup>
import { computed } from "vue"
import { useRoute } from "vue-router"

import { mergeReasoningSegments } from "@/features/chat/message/chatReasoning"
import { extractTextPreview, listAttachments } from "@/features/chat/message/multimodal"
import { useI18n } from "@/platform/i18n/i18n"
import { dateText } from "@/platform/time/dateText"

const { t } = useI18n()
const route = useRoute()

const props = defineProps({
  event: { type: Object, default: null },
  parentAgent: { type: String, default: "" },
  completedJobIds: { type: Array, default: () => [] },
})
defineEmits(["open-conversation"])

const TYPE_TONE = {
  tool_call: "text-warm-700 dark:text-warm-300",
  tool_result: "text-warm-500",
  tool_error: "text-coral-shadow dark:text-coral-light",
  subagent_call: "text-iolite",
  subagent_result: "text-iolite/70",
  subagent_error: "text-coral-shadow dark:text-coral-light",
  plugin_hook_timing: "text-aquamarine",
  compact_start: "text-amber",
  compact_complete: "text-amber",
  compact_decision: "text-amber",
  compact_replace: "text-amber",
  user_input: "text-sage",
  user_message: "text-sage",
  text_chunk: "text-warm-500",
  turn_token_usage: "text-taaffeite",
  token_usage: "text-taaffeite",
  processing_error: "text-coral-shadow dark:text-coral-light",
}

const ICON_MAP = {
  tool_call: "i-carbon-arrow-right",
  tool_result: "i-carbon-arrow-left",
  tool_error: "i-carbon-warning-alt",
  subagent_call: "i-carbon-bot",
  subagent_result: "i-carbon-bot",
  subagent_error: "i-carbon-warning-alt",
  plugin_hook_timing: "i-carbon-plug",
  compact_start: "i-carbon-collapse-all",
  compact_complete: "i-carbon-collapse-all",
  compact_decision: "i-carbon-collapse-all",
  user_input: "i-carbon-user",
  user_message: "i-carbon-user",
  text_chunk: "i-carbon-text-creation",
  turn_token_usage: "i-carbon-chart-bar",
  token_usage: "i-carbon-chart-bar",
  processing_error: "i-carbon-warning-alt",
}

const typeClass = computed(() => TYPE_TONE[props.event?.type] || "text-warm-500")
const iconClass = computed(() => ICON_MAP[props.event?.type] || "i-carbon-circle-dash")

const primaryText = computed(() => {
  const e = props.event
  if (!e) return ""
  // Multi-modal events ship ``content`` as a list of parts; flatten
  // via extractTextPreview (no length cap so the detail pane shows
  // the full text).
  const fromContent = extractTextPreview(e.content, Number.MAX_SAFE_INTEGER)
  if (fromContent) return fromContent
  const fromText = extractTextPreview(e.text, Number.MAX_SAFE_INTEGER)
  if (fromText) return fromText
  const fromOutput = extractTextPreview(e.output, Number.MAX_SAFE_INTEGER)
  if (fromOutput) return fromOutput
  if (typeof e.error === "string" && e.error) return e.error
  return ""
})

// Image attachments parsed out of multi-modal content so the detail
// pane can render them alongside the text. Falls back to legacy
// single-image fields handled below.
const contentImages = computed(() => {
  const e = props.event
  const out = []
  for (const field of ["content", "text", "output"]) {
    const list = listAttachments(e?.[field])
    for (const a of list) {
      if (a.kind === "image" && a.url) out.push(a.url)
    }
  }
  return out
})

const imageUrl = computed(() => {
  const e = props.event
  if (!e) return ""
  // assistant_image / image_gen events may carry an artifact URL or
  // data URL on a few possible field names; try each in turn.
  if (typeof e.url === "string" && e.url) return e.url
  if (typeof e.image_url === "string" && e.image_url) return e.image_url
  if (typeof e.artifact_url === "string" && e.artifact_url) return e.artifact_url
  // Resolve relative artifact paths against the session artifacts route.
  const sessionName = route.params?.name
  if (typeof e.artifact === "string" && e.artifact && sessionName) {
    return `/api/sessions/${encodeURIComponent(sessionName)}/artifacts/${e.artifact}`
  }
  return ""
})

const tokens = computed(() => {
  const e = props.event
  if (!e) return null
  const tin = e.prompt_tokens ?? e.tokens_in ?? null
  const tout = e.completion_tokens ?? e.tokens_out ?? null
  const cached = e.cached_tokens ?? e.tokens_cached ?? null
  const total = e.total_tokens ?? null
  if (tin == null && tout == null && cached == null && total == null) return null
  return { in: tin, out: tout, cached, total }
})

const subagentRef = computed(() => {
  const e = props.event
  if (!e) return null
  const type = String(e.type || "")
  if (!type.startsWith("subagent_")) return null
  const name = e.name || e.subagent_name || ""
  if (!name) return null
  const jobId = e.job_id || ""
  const isTerminalHere = type === "subagent_result" || type === "subagent_error"
  const done = isTerminalHere || (Boolean(jobId) && props.completedJobIds.includes(jobId))
  const run = e.run ?? e.subagent_run ?? null
  const label = run != null ? t("sessionViewer.detail.run", { name, run }) : String(name)
  return { jobId, name, run, parent: props.parentAgent, label, ready: Boolean(done) }
})

const reasoningSegments = computed(() => {
  const segments = props.event?._kt_assistant_segments
  if (!Array.isArray(segments)) return []
  return mergeReasoningSegments(segments).filter((segment) => segment?.type === "reasoning")
})

function reasoningSegmentText(segment) {
  if (!segment?.text) return ""
  return segment.signature
    ? `${segment.text}
[signature: ${segment.signature}]`
    : segment.text
}

const durationMs = computed(() => {
  const e = props.event
  if (e == null) return null
  if (typeof e.duration_ms === "number") return e.duration_ms
  if (typeof e.elapsed_ms === "number") return e.elapsed_ms
  return null
})

const rawJson = computed(() => {
  if (!props.event) return ""
  try {
    return JSON.stringify(props.event, null, 2)
  } catch {
    return String(props.event)
  }
})

function formatTime(ts) {
  if (!ts) return "—"
  try {
    const d = new Date(Number(ts) * 1000)
    return dateText(d)
  } catch {
    return String(ts)
  }
}

function formatDuration(ms) {
  if (ms < 1000) return `${ms < 10 ? Number(ms.toFixed(1)) : Math.round(ms)}ms`
  return `${(ms / 1000).toFixed(2)}s`
}
</script>
