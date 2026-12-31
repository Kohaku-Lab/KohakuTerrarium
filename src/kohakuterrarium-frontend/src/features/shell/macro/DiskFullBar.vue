<template>
  <div v-if="shown" ref="bar" class="kt-disk-bar fixed top-0 inset-x-0 z-50 px-3 py-1.5 kt-text-body text-center break-words border-b border-amber/40 text-warm-800 dark:text-warm-100" role="status" data-test="disk-full"><span class="i-carbon-data-base inline-block align-[-2px] mr-1.5 text-amber" aria-hidden="true" />{{ t("node.diskFull") }}<DeletedRoom /></div>
</template>

<script setup>
import { computed, defineAsyncComponent, ref } from "vue"

import { useNodeProcessStore } from "@/state/machines/nodeProcess"
import { useTopBar } from "@/design/dom/useTopBar"
import { useI18n } from "@/platform/i18n/i18n"
import { serverSilent } from "@/platform/ws/serverSilent"

/** Over every page while the disk of KT is full; the bars about what is worse go before it. */
const DeletedRoom = defineAsyncComponent(() => import("@/features/history/list/deletion/DeletedRoom.vue"))
const { t } = useI18n()
const node = useNodeProcessStore()
const bar = ref(null)
useTopBar(bar)
const shown = computed(() => node.isDiskFull && !node.isStopped && !node.hangs && !serverSilent.value)
</script>

<style scoped>
.kt-disk-bar {
  background: color-mix(in srgb, var(--kg-mark-amber) 14%, var(--kg-card));
  padding-top: calc(0.375rem + env(safe-area-inset-top));
}
</style>
