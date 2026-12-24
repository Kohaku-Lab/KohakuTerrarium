<template>
  <div v-if="node.isStopped" ref="bar" class="kt-stopped-bar kt-tap fixed top-0 inset-x-0 z-50 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 px-3 py-1.5 kt-text-body border-b border-coral/40 text-warm-800 dark:text-warm-100" role="alert" data-test="node-stopped">
    <span class="min-w-0 break-words text-center"><span class="i-carbon-warning-alt inline-block align-[-2px] mr-1.5 text-coral" aria-hidden="true" />{{ node.nextTry ? t("node.stoppedUntil", { time: node.nextTry }) : t("node.stopped") }}</span>
    <button type="button" class="shrink-0 px-3 py-0.5 rounded-md bg-[var(--kg-solid-coral)] text-white font-medium disabled:opacity-60" :disabled="node.asking" data-test="node-start" @click="start">{{ t("node.start") }}</button>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import { useNodeProcessStore } from "@/features/cluster/store/nodeProcess"
import { useTopBar } from "@/features/shell/macro/useTopBar"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** Over every page while the process of the creatures is stopped. */
const { t } = useI18n()
const node = useNodeProcessStore()
const bar = ref(null)
useTopBar(bar)

async function start() {
  try {
    await node.startAgain()
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  }
}

onMounted(node.start)
onBeforeUnmount(node.stop)
</script>

<style scoped>
.kt-stopped-bar {
  background: color-mix(in srgb, var(--kg-mark-coral) 14%, var(--kg-card));
  padding-top: calc(0.375rem + env(safe-area-inset-top));
}
</style>
