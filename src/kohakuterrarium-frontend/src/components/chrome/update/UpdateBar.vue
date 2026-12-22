<template>
  <div v-if="updateNotice" ref="bar" class="kt-update-bar fixed top-0 inset-x-0 z-40 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 px-3 py-1.5 text-xs border-b border-iolite/30 bg-[#eceaf7] dark:bg-[#25223a] text-warm-800 dark:text-warm-100" role="status" data-test="update-bar">
    <span class="min-w-0 break-words text-center"><span class="i-carbon-renew inline-block align-[-2px] mr-1.5 text-iolite dark:text-iolite-light" aria-hidden="true" />{{ losing ? t("update.unsaved", { what: losing }) : t("update.updated") }}</span>
    <span class="flex items-center gap-2 shrink-0">
      <button class="kt-update-button px-3 rounded-md bg-iolite text-white hover:bg-iolite-shadow transition-colors font-medium" data-test="update-reload" @click="reload">{{ losing ? t("update.reloadAnyway") : t("update.reload") }}</button>
      <button class="kt-update-button px-2 rounded-md text-warm-700 dark:text-warm-200 hover:bg-iolite/10 transition-colors" data-test="update-later" @click="later">{{ losing ? t("update.stay") : t("update.later") }}</button>
    </span>
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from "vue"

import { useReload } from "@/components/chrome/update/useReload"
import { dismissUpdate, updateNotice } from "@/utils/pageVersion/pageVersion"
import { useI18n } from "@/utils/i18n"

// The page starts below the bar: `#app` keeps this much free at the top.
const HEIGHT = "--kt-top-bar"

const { t } = useI18n()
const { losing, reload, stay } = useReload()
const bar = ref(null)
let observer = null

function later() {
  if (losing.value) stay()
  else dismissUpdate()
}

function follow(element) {
  observer?.disconnect()
  observer = null
  document.documentElement.style.removeProperty(HEIGHT)
  if (!element) return stay()
  const measure = () => document.documentElement.style.setProperty(HEIGHT, `${element.offsetHeight}px`)
  measure()
  if (typeof ResizeObserver === "undefined") return
  observer = new ResizeObserver(measure)
  observer.observe(element)
}

watch(bar, follow, { flush: "post" })
onBeforeUnmount(() => follow(null))
</script>

<style scoped>
.kt-update-bar {
  padding-top: calc(0.375rem + env(safe-area-inset-top));
}
.kt-update-button {
  min-height: 1.625rem;
}
@media (pointer: coarse) {
  .kt-update-button {
    min-height: 2.5rem;
  }
}
</style>
