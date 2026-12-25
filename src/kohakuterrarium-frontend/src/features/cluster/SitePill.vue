<template>
  <button v-if="show" type="button" class="kt-tap-around inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full kt-text-micro font-medium leading-none transition-colors min-w-0 bg-iolite/15 text-iolite-shadow dark:text-iolite-light hover:bg-iolite/25" :title="title" @click="$emit('click', $event)">
    <span class="i-carbon-network-3 w-3 h-3 shrink-0" />
    <span class="min-w-0 truncate py-0.5 -my-0.5">{{ t("cluster.pill.sites", { n: siteCount }) }}</span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { useClusterStore } from "@/features/cluster/store/cluster"
import { useI18n } from "@/platform/i18n/i18n"

defineEmits(["click"])

const cluster = useClusterStore()
const { t } = useI18n()

/** Only while a machine is here besides this one. */
const show = computed(() => cluster.isCluster && cluster.siteCount > 1)
const siteCount = computed(() => cluster.siteCount)
const title = computed(() => t("cluster.pill.tooltip", { n: siteCount.value }))
</script>
