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
const LOWEST = 160
// What stays free above it.
const ABOVE = 8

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
/** Where the page begins to cut what reaches further up. */
function ceiling(el) {
  let top = 0
  for (let up = el.parentElement; up; up = up.parentElement) if (getComputedStyle(up).overflowY !== "visible") top = Math.max(top, up.getBoundingClientRect().top)
  return top
}
function measure() {
  const { bottom, width } = panelEl.value.getBoundingClientRect()
  const zoom = width / panelEl.value.offsetWidth || 1
  height.value = Math.max(LOWEST, Math.min(HIGHEST, (bottom - ceiling(panelEl.value)) / zoom - ABOVE))
}
// The message box may move while the panel is open, and the window change.
const cut = typeof IntersectionObserver === "undefined" ? null : new IntersectionObserver(() => panelEl.value && measure(), { threshold: 1 })
const cameFrom = document.activeElement
onMounted(() => {
  if (!panelEl.value) return
  document.addEventListener("keydown", onKey, true)
  measure()
  cut?.observe(panelEl.value)
  document.addEventListener("pointerdown", onPress, true)
})
onBeforeUnmount(() => {
  cut?.disconnect()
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
