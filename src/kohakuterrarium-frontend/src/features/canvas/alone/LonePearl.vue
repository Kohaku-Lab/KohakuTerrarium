<template>
  <div class="kt-v2 kt-v2-canvas h-full min-h-0 flex flex-col overflow-hidden" data-test="lone-pearl">
    <TouchHeader v-if="isCompact && !canvas.active.value" :title="tab.name || t('pearl.name')" @back="back" />
    <div v-if="canvas.active.value" class="flex-1 min-h-0">
      <PearlPage v-if="isCompact" @back="back" />
      <CanvasSide v-else />
    </div>
    <div v-else class="flex-1 flex flex-col items-center justify-center gap-3 px-8 text-center kt-text-body text-warm-600 dark:text-warm-300" role="status" data-test="lone-pearl-says">
      <span v-if="sentence" class="i-carbon-paint-brush kt-text-h2 text-warm-400" />
      <p class="m-0">{{ sentence || t("pearl.loading") }}</p>
      <button v-if="sentence" type="button" class="kt-tap-around border-none bg-transparent kt-text-body text-iolite dark:text-iolite-light hover:underline" data-test="lone-pearl-all" @click="alone.leave()">{{ t("pearl.toAll") }}</button>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { provideLoneCanvas } from "@/features/canvas/alone/loneCanvas"
import { readPearlTab } from "@/features/canvas/alone/pearlTab"
import CanvasSide from "@/features/session/side/CanvasSide.vue"
import PearlPage from "@/features/session/touch/canvas/PearlPage.vue"
import TouchHeader from "@/features/shell/touch/TouchHeader.vue"
import { useTouchBack } from "@/features/shell/touch/navigation/useTouchBack"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One pearl by itself on a whole tab, read from its saved session, which need not run: the
 * canvas of a session with this one entry. When there is nothing to show, a sentence says why.
 */
const props = defineProps({ tab: { type: Object, required: true } })

const { t } = useI18n()
const { isCompact } = useDensity()
const { back } = useTouchBack()
const canvas = provideLoneCanvas(readPearlTab(props.tab.id))
const { alone } = canvas

const sentence = computed(() => {
  if (alone.gone.value) return t(alone.gone.value === "session" ? "pearl.list.gone" : "pearl.gone")
  return alone.trouble.value && t("pearl.loadFailed", { error: alone.trouble.value })
})
</script>
