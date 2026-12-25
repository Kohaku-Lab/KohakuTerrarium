<template>
  <StatusSection id="compactions" :title="t('status.compactions')" icon="i-carbon-collapse-all" :count="rows.length" :empty="!rows.length && !error" :loading="loading || rosterPending(ctx.instance.value)" :empty-label="t('status.none.compactions')">
    <div v-if="error" class="px-4 py-2 kt-text-caption text-coral" role="alert">{{ t("status.compactionsFailed", { error }) }}</div>
    <ol class="max-h-96 overflow-y-auto m-0 p-0 list-none">
      <li v-for="row in rows" :key="row.key" class="kt-v2-line border-b last:border-b-0" data-test="status-compaction">
        <button type="button" class="w-full flex flex-col gap-0.5 px-4 py-2 text-left kt-text-body hover:bg-warm-50 dark:hover:bg-warm-800/40 disabled:cursor-default" :disabled="!row.summary" :aria-expanded="row.summary ? open === row.key : undefined" @click="open = open === row.key ? '' : row.key">
          <span class="w-full flex flex-wrap items-center gap-x-2">
            <span class="font-medium text-warm-800 dark:text-warm-100">{{ row.creature }}</span>
            <span class="font-mono text-warm-500"
              >{{ t("status.compaction.round", { n: row.round }) }}<template v-if="row.status === 'done'"> · {{ t("status.compaction.messages", { n: row.messages }) }}</template></span
            >
            <span v-if="row.status === 'skipped'" class="text-warm-500">{{ t("status.compaction.skipped") }}</span>
            <span class="flex-1" />
            <time class="text-warm-500" :title="dateText(new Date(row.ts))">{{ relativeTime(row.ts, locale) }}</time>
          </span>
          <span v-if="factsOf(row)" class="w-full text-warm-500 break-words">{{ factsOf(row) }}</span>
          <span v-if="row.summary" class="w-full text-warm-600 dark:text-warm-300 break-words" :class="open === row.key ? 'whitespace-pre-wrap' : 'line-clamp-2'">{{ row.status === "skipped" ? skippedReason(t, row.summary) : plainText(summaryToRead(t, row.summary)) }}</span>
        </button>
      </li>
    </ol>
  </StatusSection>
</template>

<script setup>
import { computed, ref } from "vue"

import { skippedReason, summaryToRead } from "@/features/chat/message/compaction"
import { errorWords, idleWords, writerWords } from "@/features/chat/message/row/compactWriter.js"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { rosterPending } from "@/state/sessions/members/creatures"
import { plainText } from "@/state/message/plainText"
import { useCompactions } from "@/features/session/model/status/useCompactions"
import { useV2T } from "@/platform/i18n/sessionTexts"
import StatusSection from "@/features/session/status/StatusSection.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"
import { dateText } from "@/platform/time/dateText"

/** Every compaction of the session: whose context, how many messages it replaced, and the summary that stands for them; a click shows the whole summary. */
const ctx = useSessionV2()
const t = useV2T()
const { t: chatT, locale } = useI18n()
const open = ref("")
const factsOf = (row) =>
  [idleWords, writerWords, errorWords]
    .map((words) => words(chatT, row))
    .filter(Boolean)
    .join(" · ")
const { rows, error, loading } = useCompactions(
  ctx,
  computed(() => ctx.tab.value === "status"),
)
</script>
