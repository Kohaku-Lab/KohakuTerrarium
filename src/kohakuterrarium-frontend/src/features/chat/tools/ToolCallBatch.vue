<template>
  <div class="rounded-lg overflow-hidden min-w-0 border border-sapphire/20 dark:border-sapphire/25" :data-calls="tools.map((tc) => tc.id).join('\n')">
    <!-- What happens now, the only call, or how many there were -->
    <LineHead :expanded="expanded" :heard="heard" @press="$emit('toggle')">
      <template v-if="thinks">
        <span class="text-amber kohaku-pulse" aria-hidden="true">⚙</span>
        <span class="shrink-0 text-warm-500 dark:text-warm-400">{{ t("chat.row.thinking") }}</span>
        <span class="flex-1 truncate min-w-0 font-mono text-warm-400 dark:text-warm-500">{{ previewOf(last.text || "") }}</span>
      </template>
      <CallWords v-else-if="shown" :tc="shown" :expanded="expanded" />
      <template v-else>
        <span :class="statusIcon.class" aria-hidden="true">{{ statusIcon.icon }}</span>
        <span class="font-semibold font-mono shrink-0 text-iolite dark:text-iolite-light">{{ callCount }}</span>
        <span class="text-warm-400 dark:text-warm-500 truncate font-mono min-w-0" :class="why ? 'flex-1 [@media(pointer:coarse)]:invisible' : ''">{{ nameSummary }}</span>
      </template>
      <span v-if="why" class="kt-text-caption text-warm-500 shrink-0 max-w-[45%] truncate" :title="why" data-testid="tool-failure">{{ why }}</span>
      <span v-if="more" class="text-warm-400 dark:text-warm-500 shrink-0" data-test="batch-more">· {{ more }}</span>
      <span v-if="!thinks && !shown && !why" class="flex-1" />
      <template v-if="tools.length > 1">
        <span v-if="summary.counts.running > 1" class="shrink-0 px-1.5 py-px rounded kt-text-micro font-mono bg-amber/15 text-amber-shadow dark:text-amber-light"> {{ summary.counts.running }} {{ "⚙" }} </span>
        <span v-if="summary.counts.error > 0" class="shrink-0 px-1.5 py-px rounded kt-text-micro font-mono bg-coral/15 text-coral-shadow dark:text-coral-light"> {{ summary.counts.error }} {{ "✗" }} </span>
        <span v-if="summary.counts.interrupted > 0" class="shrink-0 px-1.5 py-px rounded kt-text-micro font-mono bg-amber/15 text-amber-shadow dark:text-amber-light"> {{ summary.counts.interrupted }} {{ "○" }} </span>
      </template>
    </LineHead>
    <CallNotes v-for="tc in noted" :key="tc.id" :tc="tc" />

    <CallMedia v-if="!expanded || (only && !toolExpanded[only.key])" :tools="tools" class="p-2 border-t border-sapphire/15 dark:border-sapphire/20 bg-sapphire/4 dark:bg-sapphire/6" />

    <!-- The parts in their order; each call and each thought opens by itself. The only call has its line in the head. -->
    <div v-if="expanded" class="bg-warm-100 dark:bg-warm-800/80 border-t border-sapphire/15 dark:border-sapphire/20 overflow-x-hidden min-w-0" :class="only ? '' : 'px-2 py-1.5 space-y-1 max-h-72 overflow-y-auto'">
      <template v-for="{ part, key } in rows" :key="key">
        <ReasoningPart v-if="isThought(part)" :part="part" :open="!!toolExpanded[key]" @toggle="$emit('tool-toggle', key, $event)" />
        <ToolCallBlock v-else-if="!only || toolExpanded[key]" :tc="part" :bare="!!only" :expanded="!!toolExpanded[key]" @toggle="$emit('tool-toggle', key, !toolExpanded[key])" />
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { isThought, summarizeBatch } from "./chatToolGrouping.js"
import { heldFor, waitsForTeam } from "./callEnd.js"
import { useI18n } from "../../../platform/i18n/i18n"
import CallMedia from "./CallMedia.vue"
import { useCallState } from "./line/callState.js"
import CallNotes from "./line/CallNotes.vue"
import CallWords from "./line/CallWords.vue"
import LineHead from "./line/LineHead.vue"
import ToolCallBlock from "./ToolCallBlock.vue"
import ReasoningPart, { previewOf } from "@/features/chat/message/thoughts/ReasoningPart.js"

const { t } = useI18n()

/** A run of calls and thoughts as one line, which opens to all of them. While it is written the line says what happens now. */
const props = defineProps({
  tools: { type: Array, required: true },
  expanded: { type: Boolean, default: false },
  toolExpanded: { type: Object, default: () => ({}) },
  // The calls with the thoughts among them, where there are any.
  parts: { type: Array, default: null },
  // Disclosure keys aligned with ``parts``, or with ``tools`` without them, so
  // that rows without an id never collapse onto the shared ``undefined`` key.
  keys: { type: Array, default: null },
  // Whether the message ends in this run and is still being written.
  live: { type: Boolean, default: false },
})

// ``tool-toggle``: the key of a row, and whether it is open then.
defineEmits(["toggle", "tool-toggle"])

const rows = computed(() => (props.parts || props.tools).map((part, at) => ({ part, key: props.keys?.[at] ?? part.id })))
const only = computed(() => (props.tools.length === 1 ? rows.value.find(({ part }) => !isThought(part)) : null))
const last = computed(() => rows.value.at(-1).part)

const running = computed(() => props.tools.find((tc) => tc.status === "running"))
const thinks = computed(() => props.live && !running.value && isThought(last.value))
/** The call the line is about, null for a line about all of them. */
const shown = computed(() => running.value || only.value?.part || (props.live && !thinks.value ? last.value : null))
/** The calls that wait for something, or whose message does. */
const noted = computed(() => (props.expanded && !only.value ? [] : props.tools.filter((tc) => tc.status === "running" || heldFor(tc) || waitsForTeam(tc))))

const thoughts = computed(() => (props.parts || []).filter(isThought).length)
const thoughtCount = computed(() => (thoughts.value ? t("chat.toolBatchThoughts", { count: thoughts.value }) : ""))
const callCount = computed(() => t("chat.toolBatchHeader", { count: props.tools.length }))
const failed = computed(() => props.tools.find((tc) => tc.status === "error"))
const { failure } = useCallState(() => failed.value || props.tools[0])
/** Why the first of several calls that failed did, where the line is about all of them. */
const why = computed(() => (thinks.value || shown.value || props.expanded ? "" : failure.value))
/** What the line counts besides what it is about; why a call failed needs the room. */
const more = computed(() => {
  if (thinks.value || (shown.value && !only.value)) return callCount.value
  return failed.value ? "" : thoughtCount.value
})

const { heardAs } = useCallState(() => shown.value || props.tools[0])
const heard = computed(() => {
  const about = thinks.value ? t("chat.row.thinking") : shown.value ? heardAs.value : [callCount.value, nameSummary.value, why.value].filter(Boolean).join(", ")
  return [about, more.value].filter(Boolean).join(", ")
})

const summary = computed(() => summarizeBatch(props.tools))
// Compact name list e.g. ``read x3, bash x1, edit x1``.  Truncated to
// the top 4 names; remainder collapses into ``+N`` so the chip
// never wraps even for very wide batches.
const nameSummary = computed(() => {
  const top = summary.value.names.slice(0, 4)
  const parts = top.map(([name, count]) => (count > 1 ? `${name} ×${count}` : name))
  const rest = summary.value.names.length - top.length
  if (rest > 0) parts.push(`+${rest}`)
  return parts.join(", ")
})

// Header status icon mirrors ToolCallBlock so the visual language is
// consistent: running > error > interrupted > done.
const statusIcon = computed(() => {
  const c = summary.value.counts
  if (c.error > 0) return { icon: "✗", class: "text-coral" }
  if (c.interrupted > 0) return { icon: "○", class: "text-amber" }
  return { icon: "✓", class: "text-sage" }
})
</script>
