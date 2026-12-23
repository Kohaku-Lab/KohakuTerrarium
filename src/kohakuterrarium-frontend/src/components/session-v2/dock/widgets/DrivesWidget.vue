<template>
  <div class="h-full min-h-0 flex flex-col" data-test="v2-widget-drives">
    <div class="shrink-0 min-h-9 flex items-center gap-2 px-3 py-1.5"><DriveCountBadges class="flex-1 min-w-0" :counts="store.counts" /><span class="flex-1" /><NewDrive /></div>
    <DriveFilters v-if="pinned && (store.order.length || filtered)" :store="store" :creatures="creatures" />
    <div class="flex-1 min-h-0 overflow-y-auto">
      <div v-if="store.error && !store.order.length" class="px-3 py-1 text-[11px] text-coral">{{ store.error }}</div>
      <div v-if="!store.loaded" class="px-3 py-6 text-center text-xs text-warm-400" role="status" data-test="drives-loading">{{ store.error ? "" : it("common.loading") }}</div>
      <div v-else-if="!rows.length" class="px-3 py-6 text-center text-xs text-warm-400" data-test="drives-empty">{{ store.order.length ? dt("list.noMatch") : t("widget.drives.empty") }}</div>
      <section v-for="group in groups" :key="group.key" :data-test="`drive-group-${group.key}`">
        <h4 v-if="showGroups" class="kt-v2-panel kt-v2-line sticky top-0 z-1 flex items-center gap-1.5 px-3 py-1 border-b text-[11px] font-medium text-warm-500">
          <span :class="group.key === UNASSIGNED ? 'i-carbon-unlink' : 'i-carbon-bot'" /><span class="flex-1 min-w-0 truncate">{{ group.name || dt("unassignedGroup") }}</span
          ><span class="font-mono font-normal">{{ group.rows.length }}</span>
        </h4>
        <DriveSummaryRow v-for="r in group.rows" :key="r.drive_id" :record="r" :names="names" :selected="isOpen(r)" :flags="store.deliveryFlags[r.drive_id]" @select="open" />
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import DriveCountBadges from "@/components/drives/DriveCountBadges.vue"
import DriveSummaryRow from "@/components/drives/DriveSummaryRow.vue"
import DriveFilters from "@/components/session-v2/drives/DriveFilters.vue"
import NewDrive from "@/components/session-v2/drives/NewDrive.vue"
import { UNASSIGNED, allDrives, groupDrives, hasDriveFilters } from "@/components/session-v2/model/drives/driveGroups"
import { useSessionV2 } from "@/components/session-v2/model/sessionContext"
import { useSessionDrives } from "@/components/session-v2/model/useSessionDrives"
import { useV2T } from "@/components/session-v2/model/v2Strings"
import { useDriveText } from "@/composables/useDriveText"
import { useI18n } from "@/utils/i18n"

/**
 * The session's drives with status and assignee, and the button that creates
 * one; a row opens its detail in the side view. Pinned to the side view it
 * also filters the list and groups it by assignee. The dock keeps the store live.
 */
const props = defineProps({ mode: { type: String, default: "widget" } })

const ctx = useSessionV2()
const t = useV2T()
const { t: it } = useI18n()
const { t: dt } = useDriveText()
const { store } = useSessionDrives(ctx)

const pinned = computed(() => props.mode === "side")
const creatures = computed(() => ctx.instance.value?.creatures || [])
const names = computed(() => new Map(creatures.value.map((c) => [c.creature_id, c.name])))
const filtered = computed(() => hasDriveFilters(store.filters))
// The floating widget shows no filters, so it never hides a drive because of one.
const rows = computed(() => (pinned.value ? store.list : allDrives(store)))
const groups = computed(() => (pinned.value ? groupDrives(rows.value, creatures.value) : [{ key: "all", name: "", rows: rows.value }]))
const showGroups = computed(() => pinned.value && (creatures.value.length > 1 || groups.value.length > 1))

function isOpen(r) {
  return ctx.side.value?.kind === "drive" && ctx.side.value.payload?.driveId === r.drive_id
}

function open(driveId) {
  ctx.closeWidget()
  ctx.openSide("drive", { driveId })
}
</script>
