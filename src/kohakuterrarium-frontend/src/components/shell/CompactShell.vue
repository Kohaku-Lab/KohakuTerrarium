<template>
  <div class="h-full w-full flex flex-col overflow-hidden bg-warm-50 dark:bg-warm-950">
    <CompactHeader v-show="!cramped" @open-rail="railOpen = true" />
    <!-- `flex flex-col` here is load-bearing: TabContent uses
         `flex-1` to claim its parent's height, which only works when
         the parent itself is a flex container. Without this, panels
         that use `h-full overflow-y-auto` (Dashboard, Settings, …)
         resolve to zero height and cannot scroll. -->
    <div class="flex-1 min-h-0 flex flex-col overflow-hidden">
      <TabContent />
    </div>
    <div v-if="!PAGES_WITH_FOOTER.includes(tabs.activeTab?.kind)" class="shrink-0 h-[env(safe-area-inset-bottom)]" />
    <CompactRailDrawer v-model:open="railOpen" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import CompactHeader from "@/components/shell/CompactHeader.vue"
import CompactRailDrawer from "@/components/shell/CompactRailDrawer.vue"
import TabContent from "@/components/shell/TabContent.vue"
import { useShellKind } from "@/composables/useShellKind"
import { useSoftKeyboard } from "@/composables/useSoftKeyboard"
import { useTouchNav } from "@/nav/useTouchNav"
import { useTabsStore } from "@/stores/tabs"

// These end in a bar of their own that keeps clear of the home bar.
const PAGES_WITH_FOOTER = ["dashboard", "attach"]
const UPRIGHT_MAX = 480

const tabs = useTabsStore()
const railOpen = ref(false)
const keyboard = useSoftKeyboard()
const { width } = useShellKind()
// A phone on its side has about 170 px left above the keyboard: all of it goes to the page.
const cramped = computed(() => keyboard.isOpen.value && width.value > UPRIGHT_MAX)
useTouchNav()
</script>
