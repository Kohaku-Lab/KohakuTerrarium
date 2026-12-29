<template>
  <div v-if="addressClosed && hosts.isSameOrigin" ref="bar" class="kt-closed-bar fixed top-0 inset-x-0 z-50 px-3 py-1.5 kt-text-body text-center break-words border-b border-amber/40 text-warm-800 dark:text-warm-100" role="alert" data-test="address-closed"><span class="i-carbon-connection-signal-off inline-block align-[-2px] mr-1.5 text-amber" aria-hidden="true" />{{ t("remote.addressClosed") }}<OtherAddressButton /></div>
</template>

<script setup>
import { ref } from "vue"

import { useTopBar } from "@/design/dom/useTopBar"
import OtherAddressButton from "@/features/shell/macro/OtherAddressButton.vue"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"
import { addressClosed } from "@/platform/ws/addressClosed"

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
