<template>
  <div v-if="updateNotice && !addressClosed" ref="bar" class="kt-update-bar kt-tap fixed top-0 inset-x-0 z-40 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 px-3 py-1.5 kt-text-body border-b border-iolite/30 text-warm-800 dark:text-warm-100" role="status" data-test="update-bar">
    <span class="min-w-0 break-words text-center"><span class="i-carbon-renew inline-block align-[-2px] mr-1.5 text-iolite dark:text-iolite-light" aria-hidden="true" />{{ losing ? t("update.unsaved", { what: losing }) : t("update.updated") }}</span>
    <span class="flex items-center gap-2 shrink-0">
      <button class="kt-update-button px-3 rounded-md bg-iolite text-white hover:bg-iolite-shadow transition-colors font-medium" data-test="update-reload" @click="reload">{{ losing ? t("update.reloadAnyway") : t("update.reload") }}</button>
      <button class="kt-update-button px-2 rounded-md text-warm-700 dark:text-warm-200 hover:bg-iolite/10 transition-colors" data-test="update-later" @click="later">{{ losing ? t("update.stay") : t("update.later") }}</button>
    </span>
  </div>
</template>

<script setup>
import { ref, watch } from "vue"

import { useTopBar } from "@/features/shell/macro/useTopBar"
import { useReload } from "@/platform/pageVersion/useReload"
import { dismissUpdate, updateNotice } from "@/platform/pageVersion/pageVersion"
import { useI18n } from "@/platform/i18n/i18n"
import { addressClosed } from "@/platform/ws/addressClosed"

const { t } = useI18n()
const { losing, reload, stay } = useReload()
const bar = ref(null)
useTopBar(bar)
watch(bar, (element) => element || stay())

function later() {
  if (losing.value) stay()
  else dismissUpdate()
}
</script>

<style scoped>
.kt-update-bar {
  background: color-mix(in srgb, var(--kg-mark-iolite) 14%, var(--kg-card));
  padding-top: calc(0.375rem + env(safe-area-inset-top));
}
.kt-update-button {
  min-height: 1.625rem;
}
</style>
