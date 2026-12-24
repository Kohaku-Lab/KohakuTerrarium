<template>
  <div v-if="open" class="absolute top-full mt-1 z-50 rounded-md border border-solid border-warm-200 dark:border-warm-700 bg-warm-50 dark:bg-warm-900 shadow-lg" @click.stop>
    <div class="px-3 py-2 border-b border-warm-200 dark:border-warm-700 flex items-center justify-between">
      <span class="kt-text-body font-medium text-warm-700 dark:text-warm-200">
        {{ t("cluster.popover.title") }}
      </span>
      <button class="text-warm-400 hover:text-warm-700 i-carbon-close w-3 h-3" :title="t('cluster.popover.close')" @click="$emit('close')" />
    </div>
    <ul class="max-h-72 overflow-y-auto kt-text-caption">
      <li v-for="site in cluster.sites" :key="site.nodeId" class="px-3 py-2 flex items-center gap-2 border-b border-warm-100 dark:border-warm-800 last:border-b-0">
        <span class="inline-block w-2 h-2 rounded-full" :class="machineStatus(site).dot" />
        <span class="font-medium text-warm-700 dark:text-warm-200 truncate">{{ machineName(site.nodeId, t) }}</span>
        <span class="ml-auto flex items-center gap-1 kt-text-micro text-warm-400">
          <span v-if="site.creatures !== null">{{ t("cluster.site.creatureCount", { n: site.creatures }) }}</span>
          <span :class="machineStatus(site).text">{{ t(machineStatus(site).label) }}</span>
        </span>
      </li>
      <li v-for="machine in cluster.away" :key="machine.nodeId" class="px-3 py-2 flex items-center gap-2 border-b border-warm-100 dark:border-warm-800 last:border-b-0" :data-test="`site-away-${machine.nodeId}`">
        <span class="i-carbon-cloud-offline shrink-0 w-2.5 h-2.5 -ml-px text-warm-400" />
        <span class="min-w-0 truncate text-warm-600 dark:text-warm-300">{{ machine.nodeId }}</span>
        <span class="ml-auto shrink-0 kt-text-micro text-warm-500">{{ awayShort(machine) }}</span>
      </li>
    </ul>
    <div v-if="cluster.error" class="px-3 py-2 kt-text-micro text-rose">
      {{ cluster.error }}
    </div>
  </div>
</template>

<script setup>
import { useMachineTexts } from "@/features/cluster/away/useMachineTexts"
import { machineName } from "@/features/cluster/machineName"
import { machineStatus } from "@/features/cluster/machineStatus"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useI18n } from "@/platform/i18n/i18n"

defineProps({
  open: { type: Boolean, default: false },
})
defineEmits(["close"])

const cluster = useClusterStore()
const { t } = useI18n()
const { awayShort } = useMachineTexts()
</script>
