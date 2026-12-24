<template>
  <div class="h-full min-h-0 overflow-y-auto p-2" data-test="v2-widget-canvas">
    <div v-if="!canvas.entries.value.length" class="px-3 py-6 text-center kt-text-caption text-warm-400">
      <b class="block pb-1 font-medium text-warm-600 dark:text-warm-300">{{ t("pearl.empty") }}</b
      >{{ t("pearl.what") }} {{ t("pearl.emptyHint") }}
    </div>
    <div class="grid gap-2" :class="mode === 'side' ? 'grid-cols-3' : 'grid-cols-2'">
      <button v-for="entry in canvas.entries.value" :key="entry.key" class="flex flex-col min-w-0 rounded-lg border kt-v2-line overflow-hidden text-left hover:border-iolite/60 transition-colors" :class="canvas.active.value?.key === entry.key ? 'ring-1 ring-iolite/50' : ''" :title="entry.name" data-test="canvas-mini-entry" @click="open(entry)">
        <div class="h-20 w-full flex items-center justify-center bg-warm-100 dark:bg-warm-800 overflow-hidden">
          <PearlPicture v-if="entry.pearl?.kind === 'image'" class="w-full h-full object-cover" :pearl="entry.pearl" />
          <img v-else-if="entry.local?.type === 'image'" :src="entry.local.content" :alt="entry.name" class="w-full h-full object-cover" loading="lazy" />
          <span v-else-if="!entry.local || entry.local.type === 'widget'" :class="entry.icon" class="text-2xl text-warm-400" data-test="canvas-mini-widget" />
          <pre v-else class="self-start flex-1 min-w-0 m-1.5 max-h-[4lh] kt-text-micro leading-snug font-mono text-warm-500 overflow-hidden whitespace-pre">{{ head(entry.local) }}</pre>
        </div>
        <div class="flex items-center gap-1 px-1.5 py-1 min-w-0 w-full">
          <span :class="entry.icon" class="kt-text-body text-warm-400 shrink-0" />
          <span class="flex-1 kt-text-body text-warm-700 dark:text-warm-200 truncate" :title="entry.name">{{ entry.name }}</span>
          <span v-if="entry.pearl && entry.pearl.versions.length > 1" class="shrink-0 kt-text-micro text-warm-400">{{ t("pearl.version", { n: entry.pearl.latest.number }) }}</span>
        </div>
      </button>
    </div>
  </div>
</template>

<script setup>
import PearlPicture from "@/features/canvas/cards/PearlPicture.vue"
import { useSessionCanvas } from "@/features/session/model/canvas/sessionCanvas"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useI18n } from "@/platform/i18n/i18n"

/** What is on the session's canvas, as thumbnails; one opens in the canvas view. */
defineProps({ mode: { type: String, default: "widget" } })

const ctx = useSessionV2()
const canvas = useSessionCanvas()
const { t } = useI18n()

// The first lines of a text item, as its thumbnail.
function head(item) {
  return typeof item.content === "string" ? item.content.slice(0, 400) : ""
}

function open(entry) {
  ctx.closeWidget()
  canvas.show(entry.key)
}
</script>
