<template>
  <nav class="kt-v2 kt-tap kt-v2-chrome kt-v2-edge shrink-0 flex border-t pb-[env(safe-area-inset-bottom)]" :aria-label="t('touch.nav.label')" data-test="touch-nav">
    <button v-for="item in ROOTS" :key="item.id" type="button" class="flex-1 min-w-0 min-h-[54px] flex flex-col items-center justify-center gap-0.5 text-xs leading-[15px] whitespace-nowrap active:bg-warm-200/60 dark:active:bg-warm-800" :class="tabs.activeId === item.id ? 'text-iolite dark:text-iolite-light font-medium' : 'text-warm-600 dark:text-warm-400'" :aria-current="tabs.activeId === item.id ? 'page' : undefined" :data-test="`touch-nav-${item.id}`" @click="tabs.openTab({ kind: item.kind, id: item.id })"><span :class="item.icon" class="text-lg" />{{ t(item.label) }}</button>
  </nav>
</template>

<script setup>
import { ROOTS } from "@/components/shell/touch/model/roots"
import { useTabsStore } from "@/stores/tabs"
import { useI18n } from "@/utils/i18n"

/** The four main pages of the touch shell. */
const tabs = useTabsStore()
const { t } = useI18n()
</script>
