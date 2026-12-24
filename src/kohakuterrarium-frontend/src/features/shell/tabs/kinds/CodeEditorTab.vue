<template>
  <div class="h-full flex flex-col items-center justify-center p-8 text-center text-warm-500 kt-text-body gap-3">
    <span class="i-carbon-code text-4xl opacity-40" />
    <div class="text-warm-700 dark:text-warm-300 font-medium">{{ t("shell.studioFile.title") }}</div>
    <div class="max-w-md kt-text-caption">{{ t("shell.studioFile.about") }}</div>
    <div class="flex gap-2 mt-2">
      <button class="btn-secondary kt-text-body px-3 py-1.5" @click="openStudio">{{ t("shell.studioFile.open") }}</button>
    </div>
    <div class="kt-text-micro text-warm-400 mt-3 font-mono">{{ tab.id }}</div>
  </div>
</template>

<script setup>
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"
import { buildStudioTabId } from "@/features/shell/tabs/store/tabsUrl"

const props = defineProps({ tab: { type: Object, required: true } })

const tabs = useTabsStore()
const { t } = useI18n()

function openStudio() {
  tabs.openTab({
    kind: "studio-editor",
    id: buildStudioTabId({ entityKind: "home" }),
    workspace: "",
    entity: "home",
    entityKind: "home",
  })
  tabs.closeTab(props.tab.id)
}
</script>
