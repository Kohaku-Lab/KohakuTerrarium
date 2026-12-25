<template>
  <div :aria-label="t('touch.session.conversations')" role="tablist" class="flex items-end gap-0 px-4 pt-2 shrink-0 min-w-0">
    <div ref="strip" class="flex items-end overflow-x-auto scrollbar-none min-w-0" @wheel="wheelAlong">
      <div v-for="row in rows" :key="row.key" role="tab" tabindex="0" :aria-selected="row.active" class="relative flex items-center gap-1.5 px-3.5 py-2 kt-text-body font-medium cursor-pointer select-none rounded-t-lg -mb-px transition-colors shrink-0" :class="row.active ? 'bg-white dark:bg-warm-900 text-warm-800 dark:text-warm-200 border border-warm-200 dark:border-warm-700 border-b-white dark:border-b-warm-900 z-10' : 'text-warm-400 dark:text-warm-500 hover:text-warm-600 dark:hover:text-warm-400 border border-transparent'" @click="$emit('pick', row)" @keydown.enter="$emit('pick', row)" @keydown.space.prevent="$emit('pick', row)" @dragover.prevent @drop.prevent.stop>
        <span v-if="row.kind === 'channel'" class="text-aquamarine-shadow dark:text-aquamarine-light font-bold shrink-0">#</span>
        <template v-else>
          <StatusDot :status="row.status" />
          <LookFace :id="row.creature.look" :size="18" />
        </template>
        <span>{{ row.name }}</span>
        <SiteChip v-if="row.home" :node-id="row.home" />
      </div>
    </div>

    <div class="flex items-center gap-2 px-2 py-2 -mb-px kt-text-micro text-warm-400 font-mono">
      <template v-if="model">
        <span class="text-warm-500" :title="model">{{ nameOfModel(model) }}</span>
        <span v-if="usage.total > 0" class="text-warm-300 dark:text-warm-600">|</span>
      </template>
      <template v-if="usage.total > 0">
        <span class="i-carbon-meter text-amber" />
        <span data-test="chat-tokens">{{ tokenWords({ in: usage.prompt, cached: usage.cached, out: usage.completion }) }}</span>
      </template>
      <template v-if="limit > 0 && usage.prompt > 0">
        <span class="text-warm-300 dark:text-warm-600">|</span>
        <span :class="contextPct >= 80 ? 'text-coral' : contextPct >= 60 ? 'text-amber' : ''" :title="t('chat.contextTitle', { current: formatTokens(usage.lastPrompt || 0), limit: formatTokens(limit) })">{{ t("common.context") }}: {{ contextPct }}%</span>
      </template>
    </div>

    <div class="flex-1 border-b border-b-warm-200 dark:border-b-warm-700" />
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { wheelAlong } from "@/design/dom/wheelAlong"
import { formatTokens } from "@/platform/cost/usage"
import StatusDot from "@/design/marks/StatusDot.vue"
import SiteChip from "@/features/cluster/SiteChip.vue"
import LookFace from "@/features/looks/figure/LookFace.vue"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { useTokenWords } from "@/platform/cost/tokenWords"
import { useI18n } from "@/platform/i18n/i18n"

/** The head of a saved session on a desktop: `rows` as tabs, and the model and use of the one shown. */
const props = defineProps({ rows: { type: Array, required: true }, chat: { type: Object, required: true } })
defineEmits(["pick"])

const { t } = useI18n()
const tokenWords = useTokenWords()
const nameOfModel = useModelNames()

const shown = computed(() => props.rows.find((row) => row.active)?.key || "")
const info = (key) => props.chat.modelByTab[shown.value]?.[key] || props.chat.sessionInfo[key]
const model = computed(() => info("llmName") || info("model") || "")
const limit = computed(() => info("compactThreshold") || 0)
const usage = computed(() => props.chat.tokenUsage[shown.value] || { prompt: 0, completion: 0, total: 0 })
const contextPct = computed(() => (limit.value ? Math.round(((usage.value.lastPrompt || 0) / limit.value) * 100) : 0))

const strip = ref(null)
watch(shown, () => strip.value?.querySelector("[aria-selected=true]")?.scrollIntoView?.({ block: "nearest", inline: "nearest" }), { flush: "post" })
</script>
