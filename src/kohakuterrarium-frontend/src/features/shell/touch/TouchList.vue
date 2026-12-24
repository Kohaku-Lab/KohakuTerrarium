<template>
  <aside :aria-label="t(rootOf(page.id).label)" class="kt-v2 kt-v2-edge min-w-0 flex flex-col overflow-hidden border-r pl-[env(safe-area-inset-left)] box-border" data-beside-pages data-test="touch-list">
    <TouchHeader v-if="page.id !== HOME" :title="t(rootOf(page.id).label)" root test-id="touch-list-header" />
    <div class="flex-1 min-h-0 flex flex-col overflow-hidden"><TabContent :tab="page" /></div>
    <slot />
  </aside>
</template>

<script setup>
import { provide } from "vue"

import TabContent from "@/features/shell/tabs/strip/TabContent.vue"
import TouchHeader from "@/features/shell/touch/TouchHeader.vue"
import { IN_LIST } from "@/features/shell/touch/inList"
import { rootOf } from "@/features/shell/touch/model/roots"
import { HOME } from "@/platform/navigation/stack"
import { useI18n } from "@/platform/i18n/i18n"

/** The left of two columns: one of the session lists (`page`, a tab), with the bar of main pages in its slot. */
defineProps({ page: { type: Object, required: true } })

const { t } = useI18n()
provide(IN_LIST, true)
</script>
