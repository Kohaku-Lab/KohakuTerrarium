<template>
  <div class="card p-4 flex flex-col gap-2" data-test="viewer-identity">
    <div class="flex flex-wrap items-start gap-2">
      <div class="min-w-48 flex-1">
        <div class="kt-text-body font-semibold text-warm-800 dark:text-warm-100 truncate" data-test="viewer-title">{{ displayName }}</div>
        <div class="kt-text-caption text-warm-600 dark:text-warm-300" data-test="viewer-summary">
          <span v-if="!summary" class="italic text-warm-400">{{ t("sessionViewer.overview.noSummary") }}</span>
          <span v-else-if="summary !== displayName">{{ summary }}</span>
          <span v-if="summary && info.summary_source" class="kt-text-caption text-warm-400">{{ summary === displayName ? "" : " · " }}{{ t(`lab.history.summary.${info.summary_source}`) }}</span>
        </div>
      </div>
      <div class="kt-identity-actions flex flex-wrap items-center gap-2">
        <el-button size="small" plain data-test="viewer-rename" @click="act(renameSession(t, sessionName, displayName))"><span class="i-carbon-edit mr-1" />{{ t("lab.history.rename") }}</el-button>
        <el-button size="small" plain data-test="viewer-edit-summary" @click="act(editSummary(t, sessionName, info.summary))"><span class="i-carbon-text-short-paragraph mr-1" />{{ t("lab.history.editSummary") }}</el-button>
        <el-button size="small" plain :loading="regenerating" data-test="viewer-regenerate" @click="regenerate"><span class="i-carbon-magic-wand mr-1" />{{ t("lab.history.regenerate") }}</el-button>
      </div>
    </div>
    <div class="kt-text-micro text-warm-400">{{ t("sessionViewer.overview.latestExchange") }}</div>
    <HistoryQuote :session-key="sessionName" :given="exchanges" />
  </div>
</template>

<script setup>
import { computed, inject, onMounted, ref, watch } from "vue"

import HistoryQuote from "@/features/history/list/HistoryQuote.vue"
import { editSummary, regenerateSummary, renameSession } from "@/features/history/list/sessionLabelActions"
import { useFollowed } from "@/state/sessions/saved/followed"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { sessionAPI } from "@/platform/api/api"
import { SAVED_SESSION_TITLE, useSavedSessionTitle } from "@/state/sessions/names/useSavedSessionTitle"
import { useI18n } from "@/platform/i18n/i18n"
import { plainLine } from "@/state/message/plainText"

/**
 * What a saved session is: its name and one-line summary (both editable,
 * the summary also regenerable) and its latest exchange, quoted.
 */
const props = defineProps({
  sessionName: { type: String, required: true },
})

const { t } = useI18n()
const detail = useSessionDetailStore()
const info = ref({})
const summary = computed(() => plainLine(info.value.summary || ""))
const localTitle = useSavedSessionTitle(
  () => props.sessionName,
  () => info.value.title || summary.value,
  (title) => {
    info.value = { ...info.value, title }
  },
)
const displayName = inject(SAVED_SESSION_TITLE, localTitle)
/** The latest exchange; null until it was read. */
const exchanges = ref(null)
const regenerating = ref(false)

async function read() {
  info.value = await sessionAPI.getExchanges(props.sessionName, 1)
  exchanges.value = info.value.exchanges || []
}

async function load() {
  try {
    await read()
  } catch {
    // In a running session it is read again, and until then nothing is said of it.
    if (detail.live) detail.missed()
    else exchanges.value ??= []
  }
}

useFollowed(detail, read)

async function act(action) {
  if (await action) {
    await Promise.all([load(), detail.loadMeta()])
  }
}

async function regenerate() {
  regenerating.value = true
  try {
    await act(regenerateSummary(t, props.sessionName))
  } finally {
    regenerating.value = false
  }
}

watch(() => props.sessionName, load)
onMounted(load)
</script>

<style scoped>
.kt-identity-actions :deep(.el-button + .el-button) {
  margin-left: 0;
}
</style>
