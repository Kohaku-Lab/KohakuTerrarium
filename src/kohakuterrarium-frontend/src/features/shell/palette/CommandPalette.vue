<template>
  <FindDialog v-if="used" />
</template>

<script setup>
import { onMounted, onUnmounted, toRef } from "vue"

import { useOnce } from "@/design/dom/useOnce"
import { LAYOUT_EVENTS, onLayoutEvent } from "@/features/shell/palette/layoutEvents"
import { usePaletteStore } from "@/features/shell/palette/palette"
import { FindDialog } from "@/features/shell/palette/lazyDialog"

/** Opens the search of the shell for Ctrl+K and whoever asks the store for it; its code loads after the first screen. */
const palette = usePaletteStore()
const used = useOnce(toRef(palette, "open"))

let unsub = () => {}
onMounted(() => {
  unsub = onLayoutEvent(LAYOUT_EVENTS.PALETTE_OPEN, () => palette.openPalette(""))
})
onUnmounted(() => unsub())
</script>
