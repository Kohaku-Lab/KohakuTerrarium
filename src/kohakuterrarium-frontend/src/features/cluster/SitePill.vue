<template>
  <button v-if="show" type="button" class="kt-tap-around inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full kt-text-micro font-medium leading-none transition-colors min-w-0 bg-iolite/15 text-iolite-shadow dark:text-iolite-light hover:bg-iolite/25" :title="title" @click="$emit('click', $event)">
    <span class="w-3 h-3 shrink-0" :class="gone ? 'i-carbon-cloud-offline' : 'i-carbon-network-3'" />
    <span class="min-w-0 truncate py-0.5 -my-0.5">{{ gone ? t("cluster.pill.away", { n: gone }) : t("cluster.pill.sites", { n: siteCount }) }}</span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { useMachineTexts } from "@/state/machines/useMachineTexts"
import { useClusterStore } from "@/state/machines/cluster"
import { useI18n } from "@/platform/i18n/i18n"

defineEmits(["click"])

const cluster = useClusterStore()
const { awaySentence } = useMachineTexts()
const { t } = useI18n()

/** Only while there is a machine besides this one, or its work waits for it. */
const show = computed(() => cluster.isCluster && (cluster.siteCount > 1 || gone.value > 0))
const gone = computed(() => cluster.listed.length)
const siteCount = computed(() => cluster.siteCount)
const title = computed(() => {
  const here = t("cluster.pill.tooltip", { n: siteCount.value })
  return [...cluster.listed.map(awaySentence), here].join("\n")
})
</script>
