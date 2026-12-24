<template>
  <div class="h-full min-h-0 flex flex-col" data-test="v2-widget-search">
    <form class="shrink-0 flex flex-col gap-1.5 px-3 py-2" @submit.prevent="run">
      <div class="flex items-center gap-1.5 rounded-md border kt-v2-line px-2 focus-within:border-iolite">
        <span class="i-carbon-search text-warm-400 kt-text-body" />
        <input ref="inputEl" v-model="query" :placeholder="t('widget.search.placeholder')" class="flex-1 min-w-0 border-none bg-transparent py-1 kt-text-body text-warm-800 dark:text-warm-100 focus:outline-none" />
        <span v-if="loading" class="i-carbon-circle-dash animate-spin text-warm-400 kt-text-body" />
      </div>
      <div class="flex items-center gap-1">
        <button v-for="m in MODES" :key="m" type="button" :class="[isCompact ? 'px-3.5 rounded-xl kt-text-body' : 'h-5 px-2 rounded-full kt-text-micro', mode_ === m ? 'bg-iolite/15 text-iolite dark:text-iolite-light' : 'text-warm-500 hover:bg-warm-100 dark:hover:bg-warm-800']" @click="setMode(m)">{{ t(`widget.search.mode.${m}`) }}</button>
      </div>
    </form>
    <div v-if="error" class="px-3 py-1 kt-text-caption text-coral">{{ error }}</div>
    <SearchReading :reading="reading" :meaning="meaning" :found="!!results.length" class="shrink-0 px-3 py-1" />
    <div class="flex-1 min-h-0 overflow-y-auto pb-2">
      <div v-if="!searched" class="px-3 py-4 text-center kt-text-caption text-warm-400">{{ t("widget.search.hint") }}</div>
      <div v-else-if="!results.length && !loading" class="px-3 py-4 text-center kt-text-caption text-warm-400">{{ t("widget.search.empty") }}</div>
      <button v-for="(r, i) in results" :key="i" class="w-full text-left px-3 py-2 enabled:hover:bg-warm-100 dark:enabled:hover:bg-warm-800/60" :disabled="!conversationOf(r)" @click="open(r)">
        <div class="flex items-center gap-1.5 kt-text-micro text-warm-400">
          <span class="i-carbon-bot" /><span class="font-medium text-warm-600 dark:text-warm-300">{{ r.agent || "—" }}</span>
          <span v-if="r.block_type">· {{ r.block_type }}</span>
          <span v-if="r.round != null">· {{ t("widget.search.at", { round: r.round, block: r.block ?? 0 }) }}</span>
          <span class="flex-1" />
          <span v-if="r.score != null" class="font-mono">{{ formatScore(r.score) }}</span>
        </div>
        <div class="mt-0.5 kt-text-body text-warm-700 dark:text-warm-200 break-words" :class="mode === 'side' ? 'line-clamp-6' : 'line-clamp-3'">{{ r.content }}</div>
      </button>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue"

import SearchReading from "@/features/history/search/SearchReading.vue"
import { useHistorySearch } from "@/features/history/search/useHistorySearch"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { savedSessionName } from "@/features/session/model/savedSession"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/features/session/model/v2Strings"
import { useDensity } from "@/platform/device/useDensity"

/** History search; a result opens its creature's conversation. */
defineProps({ mode: { type: String, default: "widget" } })

const MODES = ["auto", "fts", "semantic", "hybrid"]
const ctx = useSessionV2()
const t = useV2T()
const { isCompact } = useDensity()
const query = ref("")
const mode_ = ref("auto")
const inputEl = ref(null)
const search = useHistorySearch(() => savedSessionName(ctx))
const { results, loading, error, searched, reading, meaning } = search

function formatScore(score) {
  return typeof score === "number" ? score.toFixed(2) : String(score)
}

function setMode(m) {
  mode_.value = m
  if (searched.value) run()
}

function run() {
  return search.run({ q: query.value.trim(), mode: mode_.value, k: 20 })
}

/** The conversation a result was found in, or "" when the session shows none for it. */
function conversationOf(r) {
  if (!r.agent) return ""
  const inst = ctx.instance.value
  if ((inst?.creatures || []).some((c) => c.name === r.agent)) return tabKeyFor(r.agent, ctx.chat._rootSourceName)
  return inst?.has_root ? "root" : ""
}

function open(r) {
  ctx.chat.openTab(conversationOf(r))
  ctx.setTab("chat")
  ctx.closeWidget()
}

onMounted(() => {
  inputEl.value?.focus()
  search.prepare()
})
</script>
