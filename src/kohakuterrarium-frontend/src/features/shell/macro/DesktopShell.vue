<template>
  <div class="kt-macro-shell h-full flex flex-col overflow-hidden bg-[var(--color-bg)] dark:bg-warm-950">
    <PhoneLayoutReturn />
    <div class="flex-1 min-h-0 flex overflow-hidden">
      <RailPane />
      <StudioApp v-if="appMode === 'studio'" />
      <TabGroupContainer v-else />
    </div>
    <TabDragAvatar />
  </div>
</template>

<script setup>
import PhoneLayoutReturn from "@/features/shell/macro/PhoneLayoutReturn.vue"
import RailPane from "@/features/shell/rail/RailPane.vue"
import TabGroupContainer from "@/features/shell/tabs/strip/TabGroupContainer.vue"
import TabDragAvatar from "@/features/shell/tabs/strip/TabDragAvatar.vue"
import { useDesktopNav } from "@/features/shell/navigation/useDesktopNav"
import { useAppMode } from "@/features/shell/rail/useAppMode"
import { StudioApp } from "@/features/shell/rail/useOpenStudio"

/** The desktop's shell: the rail, and beside it the tabs or Studio. */
const { appMode } = useAppMode()
useDesktopNav()
</script>
