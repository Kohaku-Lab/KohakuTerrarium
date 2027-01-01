<template>
  <section v-if="deleted.count" data-test="studio-deleted">
    <button type="button" class="h-8 px-1.5 -ml-1.5 rounded-lg flex items-center gap-1.5 kt-text-body text-warm-600 dark:text-warm-300 hover:bg-iolite/10" :aria-expanded="open" data-test="studio-deleted-open" @click="open = !open">
      <span class="i-carbon-trash-can" aria-hidden="true" />{{ t("recentlyDeleted.title") }}<span class="kt-text-caption text-warm-500 tabular-nums">{{ deleted.count }}</span
      ><span :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" class="text-warm-400" aria-hidden="true" />
    </button>
    <ul v-if="open" class="m-0 mt-2 p-0 list-none kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
      <li v-for="one in deleted.items" :key="one.id" class="px-4 py-2.5 flex items-center gap-3" :data-test="`studio-deleted-${one.name}`">
        <span :class="iconOf(one)" class="shrink-0" aria-hidden="true" />
        <span class="min-w-0 flex-1 flex flex-col">
          <span class="kt-text-body font-medium text-warm-800 dark:text-warm-100 truncate" :title="one.place">{{ one.title }}</span>
          <span class="kt-text-caption text-warm-500 truncate tabular-nums" :title="one.place">{{ factsOf(one) }}</span>
        </span>
        <button type="button" :class="BUTTON" :disabled="busy" :aria-label="`${t('recentlyDeleted.restore')}: ${one.title}`" data-test="studio-restore" @click="during(() => bringThingsBack(t, [one.id]))"><span class="i-carbon-undo" aria-hidden="true" />{{ t("recentlyDeleted.restore") }}</button>
        <button type="button" :class="BUTTON" :disabled="busy" :title="t('recentlyDeleted.end')" :aria-label="`${t('recentlyDeleted.end')}: ${one.title}`" data-test="studio-end" @click="during(() => endThings(t, [one]))"><span class="i-carbon-trash-can text-coral" aria-hidden="true" /></button>
      </li>
    </ul>
  </section>
</template>

<script setup>
import { onMounted, ref } from "vue"

import { CREATURE_ICON, TERRARIUM_ICON, kindMeta } from "@/features/studio/app/studioKinds"
import { bringThingsBack } from "@/features/studio/deleting/deleteThing"
import { useI18n } from "@/platform/i18n/i18n"
import { useDeletedThingsStore } from "@/state/studio/deletedThings"
import { endThings } from "@/state/studio/endThings"
import { whenLabel } from "@/state/sessions/saved/historyRows"
import "@/platform/i18n/deletionTexts"

/** What was deleted in Studio lately, folded up: when, how long it stays, and the way back. */
const DAY_S = 24 * 3600
const BUTTON = "kt-v2-edge kt-v2-panel shrink-0 h-8 px-2.5 rounded-lg border kt-text-body text-warm-700 dark:text-warm-200 hover:border-iolite/50 flex items-center justify-center gap-1.5 disabled:opacity-50"

const { t } = useI18n()
const deleted = useDeletedThingsStore()
const open = ref(false)
const busy = ref(false)

function iconOf({ kind }) {
  if (kind === "creatures") return [CREATURE_ICON, "text-iolite dark:text-iolite-light"]
  if (kind === "teams") return [TERRARIUM_ICON, "text-taaffeite"]
  const { icon, accent } = kindMeta(kind)
  return [icon, accent]
}

function factsOf(one) {
  const left = Math.max(0, Math.ceil((one.until - Date.now() / 1000) / DAY_S))
  const noun = one.kind === "teams" ? t("studioDelete.team") : t(`studioApp.kind.${one.kind}.noun`)
  const when = whenLabel(new Date(one.deleted_at * 1000).toISOString(), t)
  return [noun, t("recentlyDeleted.when", { when }), t("recentlyDeleted.left", { n: left })].join(" · ")
}

async function during(work) {
  if (busy.value) return
  busy.value = true
  try {
    await work()
  } finally {
    busy.value = false
  }
}

onMounted(deleted.load)
</script>
