<template>
  <div v-if="shown" ref="bar" class="kt-replaced-bar kt-tap fixed top-0 inset-x-0 z-40 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 px-3 py-1.5 kt-text-body border-b text-warm-800 dark:text-warm-100" :class="replaced.harmed ? 'is-amber border-amber/40' : 'border-iolite/30'" role="status" data-test="replaced-bar">
    <span class="min-w-0 break-words text-center"><span class="inline-block align-[-2px] mr-1.5" :class="replaced.harmed ? 'i-carbon-warning-alt text-amber' : 'i-carbon-renew text-iolite dark:text-iolite-light'" aria-hidden="true" />{{ text }}</span>
    <span v-if="restart || !replaced.harmed" class="flex items-center gap-2 shrink-0">
      <button v-if="restart" type="button" class="px-3 py-0.5 rounded-md bg-iolite text-white font-medium hover:bg-iolite-shadow disabled:opacity-60" :disabled="asking" data-test="replaced-restart" @click="act">{{ t("replaced.restart") }}</button>
      <button v-if="!replaced.harmed" type="button" class="px-2 py-0.5 rounded-md text-warm-700 dark:text-warm-200 hover:bg-iolite/10 transition-colors" data-test="replaced-later" @click="passedOver = replaced.version">{{ t("update.later") }}</button>
    </span>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { useTopBar } from "@/design/dom/useTopBar"
import { appUpdateAPI } from "@/features/update/appUpdateApi"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { hostSupports, restartBackend } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"
import { serverSilent } from "@/platform/ws/serverSilent"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"

/** Over every page once another KT was installed in the place of the one that runs, or it was removed. */
const { t } = useI18n()
const node = useNodeProcessStore()
const bar = ref(null)
useTopBar(bar)
const asking = ref(false)
const passedOver = ref("")

const replaced = computed(() => node.replaced)
// The bars about what is worse go before it.
const shown = computed(() => replaced.value && !node.isStopped && !node.hangs && !node.isDiskFull && !serverSilent.value && (replaced.value.harmed || replaced.value.version !== passedOver.value))
const text = computed(() => {
  const { version, harmed } = replaced.value
  if (!version) return t("replaced.gone")
  return harmed ? t("replaced.harmed") : t("replaced.newer", { version })
})
/** How this page can start the KT that is installed now, if it can. */
const restart = computed(() => {
  if (!replaced.value.version) return null
  if (hostSupports("restart_backend")) return restartBackend
  return replaced.value.restarts ? appUpdateAPI.restart : null
})

async function act() {
  asking.value = true
  try {
    await restart.value()
  } catch (err) {
    asking.value = false
    ElMessage.error(apiErrorDetail(err))
  }
}

// The server that answers next is another one.
watch(shown, () => (asking.value = false))
</script>

<style scoped>
.kt-replaced-bar {
  background: color-mix(in srgb, var(--kg-mark-iolite) 14%, var(--kg-card));
  padding-top: calc(0.375rem + env(safe-area-inset-top));
}
.kt-replaced-bar.is-amber {
  background: color-mix(in srgb, var(--kg-mark-amber) 14%, var(--kg-card));
}
</style>
