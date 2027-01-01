<template>
  <section class="flex flex-col" :class="touch ? '' : 'gap-3'" :aria-label="t('recentlyDeleted.title')" data-test="recently-deleted">
    <p v-if="deleted.count" class="m-0 kt-text-caption text-warm-500" :class="touch ? 'px-4 pt-3' : ''" data-test="deleted-about">{{ t("recentlyDeleted.about", { days: deleted.days, size: formatBytes(deleted.bytes) }) }}</p>
    <div v-if="deleted.count" class="flex items-center gap-2" :class="touch ? 'pl-4 pr-1 py-1' : 'pl-4 pr-2'" role="toolbar" :aria-label="t('recentlyDeleted.title')">
      <label class="flex-1 min-w-0 flex items-center gap-3 cursor-pointer select-none kt-text-body text-warm-700 dark:text-warm-200 tabular-nums" :class="touch ? 'min-h-11' : ''">
        <input type="checkbox" :class="BOX" :checked="all" :indeterminate="chosen.length > 0 && !all" data-test="deleted-choose-all" @change="toggleAll" />
        <span class="truncate">{{ chosen.length ? t("history.chosen", { n: chosen.length }) : t("recentlyDeleted.all", { n: deleted.count }) }}</span>
      </label>
      <button type="button" :class="BUTTON" :disabled="!chosen.length || busy" data-test="deleted-restore-chosen" @click="restore(chosen)"><span class="i-carbon-undo" />{{ t("recentlyDeleted.restore") }}</button>
      <button type="button" :class="BUTTON" :disabled="!chosen.length || busy" data-test="deleted-end-chosen" @click="end(chosen)"><span class="i-carbon-trash-can text-coral" />{{ t("recentlyDeleted.end") }}</button>
    </div>

    <p v-if="!deleted.count" class="m-0 p-8 text-center kt-text-body text-warm-500" :class="touch ? '' : 'kt-v2-card'" data-test="deleted-none">{{ t(deleted.known && !deleted.days ? "recentlyDeleted.off" : "recentlyDeleted.none") }}</p>
    <ul v-else class="m-0 list-none" :class="touch ? 'p-0' : 'kt-v2-card !p-0 overflow-hidden'">
      <li v-for="one in deleted.items" :key="one.id" class="kt-v2-line border-b last:border-b-0 flex items-center gap-x-3 px-4 py-2.5" :class="[touch ? 'min-h-14' : 'hover:bg-warm-200/60 dark:hover:bg-warm-800/40', picked.has(one.id) ? 'bg-iolite/10 dark:bg-iolite/20' : '']" :data-test="`deleted-${one.name}`">
        <input type="checkbox" :class="BOX" :checked="picked.has(one.id)" :aria-label="deletedName(one)" data-test="deleted-pick" @change="toggle(one)" />
        <div class="flex-1 min-w-0">
          <div class="kt-text-body font-medium text-warm-800 dark:text-warm-100 truncate" :title="deletedName(one)">{{ deletedName(one) }}</div>
          <div class="kt-text-caption text-warm-500 tabular-nums">
            <span v-for="(fact, i) in factsOf(one)" :key="fact" class="inline-block mr-1">{{ i < factsOf(one).length - 1 ? `${fact} ·` : fact }}</span>
          </div>
        </div>
        <button type="button" :class="BUTTON" :disabled="busy" :aria-label="`${t('recentlyDeleted.restore')}: ${deletedName(one)}`" data-test="deleted-restore" @click="restore([one])"><span class="i-carbon-undo" />{{ t("recentlyDeleted.restore") }}</button>
        <button type="button" :class="BUTTON" :disabled="busy" :title="t('recentlyDeleted.end')" :aria-label="`${t('recentlyDeleted.end')}: ${deletedName(one)}`" data-test="deleted-end" @click="end([one])"><span class="i-carbon-trash-can text-coral" /></button>
      </li>
    </ul>
    <button v-if="deleted.hasMore" type="button" :class="BUTTON" class="self-center" data-test="deleted-more" @click="deleted.more()">{{ t("common.more") }}</button>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { bringBack, deletedName, endForGood } from "@/features/history/list/deletion/recentActions"
import { whenLabel } from "@/state/sessions/saved/historyRows"
import { useRecentlyDeletedStore } from "@/state/sessions/saved/recentlyDeleted"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"
import "@/platform/i18n/deletionTexts"

/**
 * The deleted sessions that can still come back, in History: when each was deleted, how long it
 * stays, and to bring one, several or all back or delete them for good. `restored` once something is back.
 */
const props = defineProps({ touch: { type: Boolean, default: false } })
const emit = defineEmits(["restored"])

const DAY_S = 24 * 3600
const BUTTON = props.touch ? "shrink-0 min-h-11 px-2.5 border-0 bg-transparent flex items-center gap-1.5 kt-text-body font-medium text-iolite dark:text-iolite-light disabled:opacity-50" : "kt-v2-edge kt-v2-panel shrink-0 h-8 px-2.5 rounded-lg border kt-text-body text-warm-700 dark:text-warm-200 hover:border-iolite/50 flex items-center justify-center gap-1.5 disabled:opacity-50"
const BOX = props.touch ? "shrink-0 w-5 h-5 rounded border-warm-300 dark:border-warm-600 accent-iolite" : "shrink-0 w-4 h-4 rounded border-warm-300 dark:border-warm-600 accent-iolite cursor-pointer"

const { t } = useI18n()
const deleted = useRecentlyDeletedStore()
const busy = ref(false)
const picked = ref(new Set())

const chosen = computed(() => deleted.items.filter((one) => picked.value.has(one.id)))
const all = computed(() => deleted.count > 0 && chosen.value.length === deleted.count)

function toggle({ id }) {
  const next = new Set(picked.value)
  if (!next.delete(id)) next.add(id)
  picked.value = next
}
async function toggleAll() {
  if (all.value) return void (picked.value = new Set())
  await deleted.loadAll()
  picked.value = new Set(deleted.items.map((one) => one.id))
}

function factsOf(one) {
  const left = Math.max(0, Math.ceil((one.until - Date.now() / 1000) / DAY_S))
  return [t("recentlyDeleted.when", { when: whenLabel(new Date(one.deleted_at * 1000).toISOString(), t) }), t("recentlyDeleted.left", { n: left }), one.joined && t("recentlyDeleted.joined", { n: one.joined }), formatBytes(one.bytes)].filter(Boolean)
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

const restore = (items) =>
  during(async () => {
    const ids = items.map((one) => one.id)
    await bringBack(t, ids)
    emit("restored")
  })
const end = (items) => during(() => endForGood(t, items))

onMounted(deleted.load)
useServerChanged(["saved_sessions"], deleted.load)
</script>
