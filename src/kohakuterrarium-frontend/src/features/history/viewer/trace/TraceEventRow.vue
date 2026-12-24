<template>
  <button class="w-full text-left flex items-start gap-2 kt-text-body py-0.5 px-1 rounded hover:bg-warm-50 dark:hover:bg-warm-800/50 cursor-pointer" :class="[selected ? 'bg-iolite/10 ring-1 ring-iolite/30' : '', dimmed ? 'opacity-40' : '']" :data-event-id="event.event_id" :data-member-sid="event.member_sid" @click="onClick">
    <span class="font-mono text-warm-400 w-16 shrink-0">{{ formatTime(event.ts) }}</span>
    <span class="w-4 shrink-0 mt-0.5" :class="iconClass" />
    <span class="font-mono w-40 tight:w-32 shrink-0 truncate" :class="typeClass">{{ event.type }}</span>
    <span class="flex-1 min-w-0 truncate text-warm-700 dark:text-warm-300">{{ summary }}</span>
    <span v-if="tokenStr" class="font-mono text-taaffeite shrink-0">{{ tokenStr }}</span>
    <span v-if="durationMs != null" class="font-mono text-warm-400 shrink-0">⏱ {{ formatDuration(durationMs) }}</span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { extractTextPreview } from "@/features/chat/message/multimodal"
import { useTokenWords } from "@/platform/cost/tokenWords"
import { useI18n } from "@/platform/i18n/i18n"
import { CLOCK_SECONDS, dateText } from "@/platform/time/dateText"

const { t } = useI18n()
const tokenWords = useTokenWords()

const props = defineProps({
  event: { type: Object, required: true },
  selected: { type: Boolean, default: false },
  dimmed: { type: Boolean, default: false },
})
const emit = defineEmits(["select"])

function onClick() {
  emit("select", props.event)
}

const TYPE_TONE = {
  tool_call: "text-warm-700 dark:text-warm-300",
  tool_result: "text-warm-500",
  tool_error: "text-coral-shadow dark:text-coral-light",
  subagent_call: "text-iolite",
  subagent_result: "text-iolite/70",
  subagent_error: "text-coral-shadow dark:text-coral-light",
  subagent_token_usage: "text-taaffeite",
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
  assistant_reasoning: "text-iolite",
  processing_error: "text-coral-shadow dark:text-coral-light",
}

const ICON_MAP = {
  tool_call: "i-carbon-arrow-right",
  tool_result: "i-carbon-arrow-left",
  tool_error: "i-carbon-warning-alt",
  subagent_call: "i-carbon-bot",
  subagent_result: "i-carbon-bot",
  subagent_error: "i-carbon-warning-alt",
  subagent_token_usage: "i-carbon-chart-bar",
  plugin_hook_timing: "i-carbon-plug",
  compact_start: "i-carbon-collapse-all",
  compact_complete: "i-carbon-collapse-all",
  compact_decision: "i-carbon-collapse-all",
  user_input: "i-carbon-user",
  user_message: "i-carbon-user",
  text_chunk: "i-carbon-text-creation",
  turn_token_usage: "i-carbon-chart-bar",
  token_usage: "i-carbon-chart-bar",
  assistant_reasoning: "i-carbon-idea",
  processing_error: "i-carbon-warning-alt",
}

const typeClass = computed(() => TYPE_TONE[props.event.type] || "text-warm-500")
const iconClass = computed(() => ICON_MAP[props.event.type] || "i-carbon-circle-dash")

const summary = computed(() => {
  const e = props.event
  if (!e) return ""
  // Multi-modal: content / text may be an array of parts; flatten via
  // extractTextPreview so we never render raw [object Object] or a
  // base64 image blob in the trace row.
  const fromContent = extractTextPreview(e.content, 200)
  if (fromContent) return fromContent
  const fromText = extractTextPreview(e.text, 200)
  if (fromText) return fromText
  const fromOutput = extractTextPreview(e.output, 200)
  if (fromOutput) return fromOutput
  if (e.tool) return String(e.tool)
  if (e.name) {
    const modelIdentity = e.type === "subagent_call" ? e.llm_name || e.model : ""
    return modelIdentity ? `${e.name} · ${modelIdentity}` : String(e.name)
  }
  if (Array.isArray(e._kt_assistant_segments)) {
    const first = e._kt_assistant_segments.find((s) => s?.type === "reasoning")
    if (first?.text) return first.text
  }
  if (Array.isArray(e.hooks)) return e.hooks.map((h) => `${h.plugin} ${h.hook} ×${h.count}`).join(", ")
  if (e.error) return String(e.error)
  if (e.summary) return String(e.summary)
  return ""
})

const tokenStr = computed(() => {
  const e = props.event || {}
  const tin = Number(e.prompt_tokens ?? e.tokens_in ?? 0)
  const tout = Number(e.completion_tokens ?? e.tokens_out ?? 0)
  const cached = Number(e.cached_tokens ?? e.tokens_cached ?? 0)
  if (!tin && !tout && !cached) return madeText(e)
  return tokenWords({ in: tin, cached, out: tout })
})

/** The pictures or the video an event tells of, and their size. */
function madeText(event) {
  const made = ["pictures", "videos"].filter((kind) => event[kind]).map((kind) => t(`cost.${kind}`, { n: event[kind] }))
  return made.length ? [...made, event.size].filter(Boolean).join(" · ") : ""
}

const durationMs = computed(() => {
  const e = props.event
  if (e == null) return null
  if (typeof e.duration_ms === "number") return e.duration_ms
  if (typeof e.elapsed_ms === "number") return e.elapsed_ms
  return null
})

function formatTime(ts) {
  if (!ts) return "—"
  try {
    const d = new Date(Number(ts) * 1000)
    return dateText(d, { ...CLOCK_SECONDS, hourCycle: "h23" })
  } catch {
    return String(ts)
  }
}

function formatDuration(ms) {
  if (ms < 1000) return `${ms < 10 ? Number(ms.toFixed(1)) : Math.round(ms)}ms`
  return `${(ms / 1000).toFixed(1)}s`
}
</script>
