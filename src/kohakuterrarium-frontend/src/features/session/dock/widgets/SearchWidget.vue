<template>
  <div class="h-full min-h-0 flex flex-col" data-test="v2-widget-search">
    <form class="shrink-0 flex flex-col gap-1.5 px-3 py-2" @submit.prevent="run">
      <div class="flex items-center gap-1.5 rounded-md border kt-v2-line px-2 focus-within:border-iolite">
        <span class="i-carbon-search text-warm-400 kt-text-body" />
        <input ref="inputEl" v-model="query" :placeholder="t('widget.search.placeholder')" class="flex-1 min-w-0 border-none bg-transparent py-1 kt-text-body text-warm-800 dark:text-warm-100 focus:outline-none" />
        <span v-if="loading" class="i-carbon-circle-dash animate-spin text-warm-400 kt-text-body" />
      </div>
      <Segments :model-value="mode_" :options="MODES.map((m) => ({ id: m, label: t(`widget.search.mode.${m}`) }))" :label="t('widget.search.title')" test-id="search-mode" @update:model-value="setMode" />
    </form>
    <div v-if="error" class="px-3 py-1 kt-text-caption text-coral">{{ error }}</div>
    <SearchReading :reading="reading" :meaning="meaning" :words-only="wordsOnly" :found="!!results.length" class="shrink-0 px-3 py-1" />
    <div class="flex-1 min-h-0 overflow-y-auto pb-2">
      <div v-if="!searched" class="px-3 py-4 text-center kt-text-caption text-warm-400">{{ t("widget.search.hint") }}</div>
      <div v-else-if="!results.length && !loading" class="px-3 py-4 text-center kt-text-caption text-warm-400">{{ t("widget.search.empty") }}</div>
      <button v-for="(r, i) in results" :key="i" data-test="search-hit" class="w-full text-left px-3 py-2 enabled:hover:bg-warm-200/60 dark:enabled:hover:bg-warm-800/60" :disabled="!conversationOf(r)" @click="open(r)">
        <div class="flex items-center gap-1.5 kt-text-micro text-warm-400">
          <span class="i-carbon-bot" /><span class="font-medium text-warm-600 dark:text-warm-300">{{ r.agent || "—" }}</span>
          <span v-if="r.block_type">· {{ KINDS.has(r.block_type) ? t(`widget.search.kind.${r.block_type}`) : r.block_type }}</span>
          <span v-if="r.round != null">· {{ t("widget.search.at", { round: r.round, block: r.block ?? 0 }) }}</span>
          <span class="flex-1" />
          <span v-if="r.score != null && !isCompact" class="font-mono">{{ formatScore(r.score) }}</span>
        </div>
        <div class="mt-0.5 kt-text-body text-warm-700 dark:text-warm-200 break-words" :class="mode === 'side' ? 'line-clamp-6' : 'line-clamp-3'">{{ plain(r.content || "") }}</div>
      </button>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue"

import Segments from "@/design/choice/Segments.vue"
import SearchReading from "@/features/history/search/SearchReading.vue"
import { useHistorySearch } from "@/features/history/search/useHistorySearch"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { savedSessionName } from "@/features/session/model/savedSession"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/features/session/model/v2Strings"
import { plain } from "@/features/room/model/rows"
import { useDensity } from "@/platform/device/useDensity"

/** History search; a result opens its creature's conversation where it was said. */
defineProps({ mode: { type: String, default: "widget" } })

const MODES = ["auto", "fts", "semantic", "hybrid"]
const KINDS = new Set(["user", "text", "tool_call", "tool_result", "trigger", "channel", "subagent"])
const ctx = useSessionV2()
const { isCompact } = useDensity()
const t = useV2T()
const query = ref("")
const mode_ = ref("auto")
const inputEl = ref(null)
const search = useHistorySearch(() => savedSessionName(ctx))
const { results, loading, error, searched, reading, meaning, wordsOnly } = search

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
  const tab = conversationOf(r)
  if (r.round != null) ctx.chat.landing = { tab, said: { turn: r.round, text: r.content || "", tool: r.tool_name || "" } }
  ctx.chat.openTab(tab)
  ctx.setTab("chat")
  ctx.closeWidget()
}

onMounted(() => {
  inputEl.value?.focus()
  search.prepare()
})
</script>
