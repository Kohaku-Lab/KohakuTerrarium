<template>
  <div class="rounded-lg overflow-hidden min-w-0 border border-sapphire/20 dark:border-sapphire/25" :data-calls="tools.map((tc) => tc.id).join('\n')">
    <!-- Header: total + per-tool breakdown + status counters -->
    <div role="button" tabindex="0" :aria-expanded="expanded" :aria-label="expanded ? t('chat.toolBatchCollapse') : t('chat.toolBatchExpand')" class="flex items-center gap-2 kt-text-caption px-3 py-1.5 [@media(pointer:coarse)]:min-h-11 cursor-pointer select-none min-w-0 bg-sapphire/8 dark:bg-sapphire/12" @click="$emit('toggle')" @keydown.enter="$emit('toggle')" @keydown.space.prevent="$emit('toggle')">
      <span :class="statusIcon.class">{{ statusIcon.icon }}</span>
      <span class="font-semibold font-mono shrink-0 text-iolite dark:text-iolite-light">
        {{ t("chat.toolBatchHeader", { count: summary.total }) }}
      </span>
      <span class="text-warm-400 dark:text-warm-500 truncate font-mono min-w-0">{{ nameSummary }}</span>
      <span v-if="thoughts" class="text-warm-400 dark:text-warm-500 shrink-0" data-test="batch-thoughts">· {{ t("chat.toolBatchThoughts", { count: thoughts }) }}</span>
      <span class="flex-1" />
      <span v-if="summary.counts.running > 0" class="shrink-0 px-1.5 py-px rounded kt-text-micro font-mono bg-amber/15 text-amber-shadow dark:text-amber-light"> {{ summary.counts.running }} {{ "⚙" }} </span>
      <span v-if="summary.counts.error > 0" class="shrink-0 px-1.5 py-px rounded kt-text-micro font-mono bg-coral/15 text-coral-shadow dark:text-coral-light"> {{ summary.counts.error }} {{ "✗" }} </span>
      <span v-if="summary.counts.interrupted > 0" class="shrink-0 px-1.5 py-px rounded kt-text-micro font-mono bg-amber/15 text-amber-shadow dark:text-amber-light"> {{ summary.counts.interrupted }} {{ "○" }} </span>
      <span class="i-carbon-chevron-down text-warm-400 transition-transform kt-text-micro shrink-0" :class="{ 'rotate-180': expanded }" />
    </div>

    <div v-if="!expanded && mediaParts.length" class="tool-batch-media p-2 border-t border-sapphire/15 dark:border-sapphire/20 bg-sapphire/4 dark:bg-sapphire/6" :class="mediaParts.length > 1 ? 'tool-batch-many' : ''">
      <template v-for="({ part, title }, i) in mediaParts" :key="i">
        <figure v-if="part.type === 'image_url'">
          <MediaImage :src="part.image_url.url" :alt="title" image-class="tool-batch-image kt-see-through" @dragstart="dragToolImageOut($event, part.image_url.url)" />
          <figcaption v-if="title" class="truncate kt-text-caption text-warm-500" :title="title">{{ title }}</figcaption>
        </figure>
        <GivenFile v-else class="col-span-full" :file="part.file" />
      </template>
    </div>

    <!-- Expanded list: each call, and each thought between them, opens by itself. -->
    <div v-if="expanded" class="px-2 py-1.5 space-y-1 bg-warm-100 dark:bg-warm-800/80 border-t border-sapphire/15 dark:border-sapphire/20 max-h-72 overflow-y-auto overflow-x-hidden min-w-0">
      <template v-for="{ part, key } in rows" :key="key">
        <ReasoningPart v-if="isThought(part)" :part="part" :open="!!toolExpanded[key]" @toggle="$emit('tool-toggle', key, $event)" />
        <ToolCallBlock v-else :tc="part" :expanded="!!toolExpanded[key]" @toggle="$emit('tool-toggle', key, !toolExpanded[key])" />
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { isThought, summarizeBatch } from "./chatToolGrouping.js"
import { argsOf } from "./toolArgs.js"
import { useMediaParts } from "@/features/markdown/media/mediaResolver.js"
import { useI18n } from "../../../platform/i18n/i18n"
import ToolCallBlock from "./ToolCallBlock.vue"
import { usePearlHost } from "@/features/canvas/cards/pearlHost"
import { isMediaPinned } from "./pinnedMedia.js"
import { dragToolImageOut } from "./toolImageDrag.js"
import { MediaImage } from "@/features/markdown/media/MediaPreview.js"
import GivenFile from "../message/GivenFile.vue"
import ReasoningPart from "../message/ReasoningPart.js"

const { t } = useI18n()
const shownMedia = useMediaParts()
const pearlHost = usePearlHost()

const props = defineProps({
  tools: { type: Array, required: true },
  expanded: { type: Boolean, default: false },
  toolExpanded: { type: Object, default: () => ({}) },
  // The calls with the thoughts among them, where there are any.
  parts: { type: Array, default: null },
  // Disclosure keys aligned with ``parts``, or with ``tools`` without them, so
  // that rows without an id never collapse onto the shared ``undefined`` key.
  keys: { type: Array, default: null },
})

// ``tool-toggle``: the key of a row, and whether it is open then.
defineEmits(["toggle", "tool-toggle"])

const rows = computed(() => (props.parts || props.tools).map((part, at) => ({ part, key: props.keys?.[at] ?? part.id })))

const thoughts = computed(() => (props.parts || []).filter(isThought).length)
const summary = computed(() => summarizeBatch(props.tools))
// Only pinned media stays above the fold; the rest lives in each
// ToolCallBlock and appears when that block is expanded.
const mediaParts = computed(() => props.tools.filter((tool) => isMediaPinned(tool, Boolean(pearlHost))).flatMap((tool) => shownMedia(tool.resultParts).map((part) => ({ part, title: titleOf(tool) }))))
/** The name a call gave to what it made. */
function titleOf(tool) {
  const { title } = argsOf(tool) || {}
  return typeof title === "string" ? title : ""
}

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
  if (c.running > 0) return { icon: "⚙", class: "text-amber kohaku-pulse" }
  if (c.error > 0) return { icon: "✗", class: "text-coral" }
  if (c.interrupted > 0) return { icon: "○", class: "text-amber" }
  return { icon: "✓", class: "text-sage" }
})
</script>

<style scoped>
/* What a row of calls made stands side by side, small; a click shows one large. */
.tool-batch-many {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(9rem, 28%), 1fr));
  gap: 0.5rem;
}
.tool-batch-media > figure {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  min-width: 0;
  margin: 0;
}
.tool-batch-media :deep(.tool-batch-image) {
  display: block;
  align-self: flex-start;
  max-width: 100%;
  max-height: 35vh;
  border-radius: 0.5rem;
}
</style>
