<template>
  <div class="h-full min-h-0 flex flex-col overflow-hidden">
    <div class="px-4 py-2 shrink-0 flex items-center gap-2 kt-text-caption text-warm-500">
      <span class="i-carbon-flow" />
      <span>{{ detail.live ? t("saved.live") : t("saved.stored") }}</span>
      <DriveCountBadges :counts="store.counts" />
      <span class="ml-auto kt-text-caption text-warm-400">{{ t("saved.readOnly") }}</span>
    </div>
    <div class="flex-1 min-h-0 flex">
      <div v-show="!(isCompact && store.selected)" class="saved-list-pane" :class="{ '!w-full': isCompact || !store.selected }">
        <div v-if="store.loading || (detail.live && !store.loaded)" class="text-warm-400 kt-text-caption py-6 text-center">{{ t("list.loading") }}</div>
        <div v-else-if="store.list.length === 0" class="text-warm-400 kt-text-caption py-8 text-center px-3">{{ t("saved.none") }}</div>
        <div v-else class="flex flex-col">
          <DriveSummaryRow v-for="r in store.list" :key="r.drive_id" :record="r" :names="names" :selected="store.selectedId === r.drive_id" :flags="store.deliveryFlags[r.drive_id]" @select="store.select" />
        </div>
      </div>
      <div v-if="store.selected" class="saved-detail-pane">
        <DriveDetail :record="store.selected" :names="names" :detail="store.detail" :deliveries="store.deliveries[store.selectedId] || []" :flags="store.deliveryFlags[store.selectedId]" :allowed-actions="[]" readonly closable @close="store.selectedId = null" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, watch } from "vue"

import DriveCountBadges from "@/features/drives/DriveCountBadges.vue"
import DriveDetail from "@/features/drives/DriveDetail.vue"
import DriveSummaryRow from "@/features/drives/DriveSummaryRow.vue"
import { useDriveText } from "@/features/drives/store/useDriveText"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { useDrivesStore } from "@/features/drives/store/drives"
import { useFollowed } from "@/state/sessions/saved/followed"
import { useDensity } from "@/platform/device/useDensity"

// Read-only viewer: no polling/WS, selection stays read-only. A live
// session (inspector) reads the live ``/sessions/{sid}/drives`` route so
// running rows actually show — its saved sidecar read returns [] under
// the writer lock; a saved session reads the persisted sidecar. A distinct
// scope keeps it isolated from any live workspace showing the same name.
const detail = useSessionDetailStore()
const { t } = useDriveText()
// A phone has the room for the list or for one drive.
const { isCompact } = useDensity()
const names = computed(() => new Map(Object.entries(detail.names)))
const store = useDrivesStore(`${detail.live ? "live" : "saved"}:${detail.name || "session"}`)

useFollowed(detail, async () => {
  store.error = ""
  await store.reconcile()
  if (store.error) throw new Error(store.error)
})

watch(
  () => detail.name,
  (name) => {
    if (!name) return
    if (detail.live) store.load(name)
    else store.loadSaved(name)
  },
  { immediate: true },
)
</script>

<style scoped>
.saved-list-pane {
  width: 20rem;
  flex-shrink: 0;
  overflow-y: auto;
  border-right: 1px solid color-mix(in srgb, var(--kt-color-warm-500, #8a8480) 18%, transparent);
}
.saved-detail-pane {
  flex: 1 1 0;
  min-width: 0;
}
</style>
