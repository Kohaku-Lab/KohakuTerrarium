<template>
  <FindDialog v-if="used" @field-focused="fieldHasKeys" />
</template>

<script setup>
import { onMounted, onUnmounted, toRef } from "vue"

import { useOnce } from "@/design/dom/useOnce"
import { LAYOUT_EVENTS, onLayoutEvent } from "@/state/palette/layoutEvents"
import { usePaletteStore } from "@/state/palette/palette"
import { FindDialog } from "@/features/shell/palette/lazyDialog"
import { useEarlyKeys } from "@/features/shell/palette/useEarlyKeys"

/** Opens the search of the shell for Ctrl+K and whoever asks the store for it; its code loads after the first screen. */
const palette = usePaletteStore()
const used = useOnce(toRef(palette, "open"))
const fieldHasKeys = useEarlyKeys(palette)

let unsub = () => {}
onMounted(() => {
  unsub = onLayoutEvent(LAYOUT_EVENTS.PALETTE_OPEN, () => palette.openPalette(""))
})
onUnmounted(() => unsub())
</script>
