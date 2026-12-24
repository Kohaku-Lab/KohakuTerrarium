<template>
  <StatusSection id="drives" :title="t('status.drives')" icon="i-carbon-task" :count="rows.length" :empty="!rows.length || !store.loaded" :loading="!store.loaded && !store.error" :empty-label="none">
    <template #actions><NewDrive /></template>
    <div v-if="isCompact">
      <button v-for="row in rows" :key="row.drive_id" type="button" class="kt-v2-line border-x-0 border-t-0 w-full min-h-14 flex items-center gap-3 px-4 py-2 border-b last:border-b-0 text-left active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`status-drive-${row.drive_id}`" @click="ctx.openSide('drive', { driveId: row.drive_id })">
        <span :class="[statusDisplay(row.status).icon, TONE_TEXT[statusDisplay(row.status).tone]]" class="shrink-0" />
        <span class="flex-1 min-w-0">
          <span class="block truncate kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ row.title || row.drive_id }}</span>
          <span class="block truncate kt-text-caption text-warm-500">{{ driveStatus(row.status) }} · {{ row.kind || "—" }} · {{ assigneeName(row.assignee_creature_id) }}</span>
          <span v-if="changed(row)" class="block truncate kt-text-caption text-warm-500">{{ changed(row) }}</span>
        </span>
        <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
      </button>
    </div>
    <table v-else class="w-full kt-text-body whitespace-nowrap">
      <thead class="kt-text-caption text-warm-500 text-left">
        <tr class="border-b kt-v2-line">
          <th class="font-medium px-4 py-2">{{ t("status.col.title") }}</th>
          <th class="font-medium px-2 py-2">{{ t("status.col.status") }}</th>
          <th class="font-medium px-2 py-2">{{ t("status.col.kind") }}</th>
          <th class="font-medium px-2 py-2">{{ t("status.col.owner") }}</th>
          <th class="font-medium px-4 py-2">{{ t("status.col.assignee") }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.drive_id" class="border-b last:border-b-0 kt-v2-line hover:bg-warm-50 dark:hover:bg-warm-800/40 cursor-pointer" :data-test="`status-drive-${row.drive_id}`" @click="ctx.openSide('drive', { driveId: row.drive_id })">
          <td class="px-4 py-1.5 font-medium text-warm-800 dark:text-warm-100 truncate w-full max-w-0 min-w-32">{{ row.title || row.drive_id }}</td>
          <td class="px-2 py-1.5">
            <span class="flex items-center gap-1 whitespace-nowrap" :class="TONE_TEXT[statusDisplay(row.status).tone]"><span :class="statusDisplay(row.status).icon" />{{ driveStatus(row.status) }}</span>
            <span v-if="changed(row)" class="block text-warm-500">{{ changed(row) }}</span>
          </td>
          <td class="kt-text-caption px-2 py-1.5 text-warm-500">{{ row.kind || "—" }}</td>
          <td class="px-2 py-1.5 max-w-40 truncate text-warm-600 dark:text-warm-300">{{ words.who(row.owner, names) }}</td>
          <td class="px-4 py-1.5 max-w-40 truncate text-warm-600 dark:text-warm-300">{{ assigneeName(row.assignee_creature_id) }}</td>
        </tr>
      </tbody>
    </table>
  </StatusSection>
</template>

<script setup>
import { computed } from "vue"

import NewDrive from "@/features/session/drives/NewDrive.vue"
import { creatureNames } from "@/features/session/model/creatureNames"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { machinesAway } from "@/features/session/model/widgets/machinesAway"
import { useSessionDrives } from "@/features/session/model/useSessionDrives"
import { useV2T } from "@/features/session/model/v2Strings"
import StatusSection from "@/features/session/status/StatusSection.vue"
import { useDensity } from "@/platform/device/useDensity"
import { useDriveText } from "@/features/drives/store/useDriveText"
import { useNow } from "@/platform/time/useNow"
import { TONE_TEXT, statusDisplay } from "@/features/drives/store/driveStatus"

/** The session's drives with status, kind, owner and assignee; a row opens its detail beside the chat (full screen on phones). */
const ctx = useSessionV2()
const t = useV2T()
const { isCompact } = useDensity()
const words = useDriveText()
const { status: driveStatus } = words
const now = useNow(30000)
const { store } = useSessionDrives(ctx, { poll: true, kept: true })

const names = computed(() => creatureNames(ctx.instance.value))
const rows = computed(() => store.order.map((id) => store.records[id]).filter(Boolean))

function assigneeName(id) {
  if (!id) return t("status.unassigned")
  return names.value.get(id) || id
}

const away = machinesAway(ctx.chat)
const none = computed(() => {
  if (away.value) return t("widget.drives.away", { machine: away.value })
  return store.loaded ? t("status.none.drives") : store.error
})

const changed = (row) => words.change(row, names.value, now.value)
</script>
