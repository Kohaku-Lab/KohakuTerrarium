<template>
  <Teleport to="body">
    <div v-if="shown" class="fixed z-[10000] pointer-events-none flex items-center gap-1.5 h-8 pl-3 pr-1.5 kt-text-body rounded-md border border-solid border-warm-300 dark:border-warm-600 shadow-lg select-none" :class="active ? 'bg-[var(--kt-shell-tab-active)] text-warm-800 dark:text-warm-200' : 'bg-warm-50 dark:bg-warm-800 text-warm-700 dark:text-warm-200'" :style="style" data-test="tab-drag-avatar">
      <span :class="icon" class="kt-text-body shrink-0" />
      <span class="truncate max-w-32">{{ title }}</span>
    </div>
  </Teleport>
</template>

<script setup>
import { computed } from "vue"

import { avatarPlacement } from "@/features/shell/tabs/strip/tabStripLayout"
import { useSplitDrag } from "@/features/shell/tabs/strip/useSplitDrag"
import { ownPx } from "@/platform/device/pageZoom"

const drag = useSplitDrag()
const avatar = computed(() => drag.avatar.value)
const shown = computed(() => Boolean(avatar.value?.visible))
const title = computed(() => avatar.value?.title ?? "")
const icon = computed(() => avatar.value?.icon ?? "")
const active = computed(() => Boolean(avatar.value?.active))
const style = computed(() => {
  const current = avatar.value
  if (!current) return {}
  const spot = avatarPlacement({ x: current.x, y: current.y }, { x: current.grabX, y: current.grabY }, { width: current.width, height: current.height }, drag.stripHover.value?.row ?? null)
  return {
    left: `${ownPx(spot.left)}px`,
    top: `${ownPx(spot.top)}px`,
    width: `${ownPx(current.width)}px`,
    height: `${ownPx(current.height)}px`,
  }
})
</script>
