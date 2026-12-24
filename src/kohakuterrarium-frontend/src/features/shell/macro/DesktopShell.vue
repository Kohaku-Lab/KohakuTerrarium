<template>
  <div class="kt-macro-shell h-full flex flex-col overflow-hidden bg-[var(--color-bg)] dark:bg-warm-950">
    <button type="button" class="kt-skip kt-text-body" data-test="skip" @click="skip">{{ t("keys.skip") }}</button>
    <PhoneLayoutReturn />
    <div class="flex-1 min-h-0 flex overflow-hidden">
      <RailPane />
      <StudioApp v-if="appMode === 'studio'" role="main" data-region data-page />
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
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"
import { enterPage } from "@/platform/keyboard/focus/regions"
import { StudioApp } from "@/features/shell/rail/useOpenStudio"

/** The desktop's shell: the rail, and beside it the tabs or Studio. */
const { appMode } = useAppMode()
useDesktopNav()
const { t } = useI18n()
const tabs = useTabsStore()

/** To the page in use, past the rail. */
function skip() {
  const group = document.querySelector(`[data-tab-group-content="${tabs.focusedGroupId}"] [data-page]`)
  enterPage(group || document.querySelector("[data-page]"))
}
</script>
