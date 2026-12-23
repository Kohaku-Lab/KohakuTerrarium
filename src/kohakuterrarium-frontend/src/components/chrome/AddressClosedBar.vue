<template>
  <div v-if="addressClosed && hosts.isSameOrigin" ref="bar" class="kt-closed-bar fixed top-0 inset-x-0 z-50 px-3 py-1.5 text-xs text-center break-words border-b border-amber/40 text-warm-800 dark:text-warm-100" role="alert" data-test="address-closed"><span class="i-carbon-connection-signal-off inline-block align-[-2px] mr-1.5 text-amber" aria-hidden="true" />{{ t("remote.addressClosed") }}</div>
</template>

<script setup>
import { ref } from "vue"

import { useTopBar } from "@/components/chrome/useTopBar"
import { useHostsStore } from "@/stores/hosts"
import { useI18n } from "@/utils/i18n"
import { addressClosed } from "@/utils/remote/addressClosed"

/** Says that this page gets nothing more until somebody at the computer opens its address again. */
const { t } = useI18n()
const hosts = useHostsStore()
const bar = ref(null)
useTopBar(bar)
</script>

<style scoped>
.kt-closed-bar {
  background: color-mix(in srgb, var(--kg-mark-amber) 14%, var(--kg-card));
  padding-top: calc(0.375rem + env(safe-area-inset-top));
}
</style>
