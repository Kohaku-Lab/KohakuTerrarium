<template>
  <AppSheet v-if="isCompact" full :title="t('stickers.title')" body-class="flex flex-col" test-id="stickers" @close="emit('close')"><StickerPanel class="flex-1 min-h-0 px-3 pt-3" touch @pick="pick" /></AppSheet>
  <section v-else ref="panelEl" class="sticker-float kt-v2-float kt-v2-edge rounded-xl border shadow-xl" role="dialog" :aria-label="t('stickers.title')" :style="{ height: `${height}px` }" data-over-composer data-test="stickers"><StickerPanel class="h-full min-h-0 p-3 pb-0" @pick="pick" /></section>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import StickerPanel from "@/features/stickers/StickerPanel.vue"
import { tokenOf, usedSticker } from "@/features/stickers/store"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** The stickers over a message box, on touch screens a sheet. Emits `send` with the text for the chosen one. */
const emit = defineEmits(["send", "close"])

const HIGHEST = 440
const LOWEST = 220
// What stays free above it.
const ABOVE = 56

const { t, locale } = useI18n()
const { isCompact } = useDensity()
const panelEl = ref(null)
const height = ref(HIGHEST)

function pick(sticker) {
  usedSticker(sticker)
  emit("send", tokenOf(sticker, locale.value))
  emit("close")
}

function onPress(event) {
  if (panelEl.value?.contains(event.target) || event.target.closest?.("[data-test='stickers-open']")) return
  emit("close")
}
// Escape closes it wherever the focus is, and stops nothing else.
function onKey(event) {
  if (event.key !== "Escape" || event.isComposing) return
  event.preventDefault()
  event.stopPropagation()
  emit("close")
}
const cameFrom = document.activeElement
onMounted(() => {
  if (!panelEl.value) return
  document.addEventListener("keydown", onKey, true)
  const box = panelEl.value.parentElement.getBoundingClientRect()
  height.value = Math.max(LOWEST, Math.min(HIGHEST, box.top - ABOVE))
  document.addEventListener("pointerdown", onPress, true)
})
onBeforeUnmount(() => {
  document.removeEventListener("pointerdown", onPress, true)
  document.removeEventListener("keydown", onKey, true)
  if (panelEl.value?.contains(document.activeElement)) cameFrom?.focus?.({ preventScroll: true })
})
</script>

<style scoped>
.sticker-float {
  position: absolute;
  z-index: 50;
  bottom: calc(100% + 0.5rem);
  left: 0;
  width: min(26rem, 100%);
  overflow: hidden;
}
</style>
