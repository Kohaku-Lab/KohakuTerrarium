<template>
  <aside class="kt-v2 kt-v2-edge min-w-0 flex flex-col overflow-hidden border-r pl-[env(safe-area-inset-left)] box-border" data-test="touch-list">
    <TouchHeader v-if="page.id !== HOME" :title="t(rootOf(page.id).label)" root test-id="touch-list-header" />
    <div class="flex-1 min-h-0 flex flex-col overflow-hidden"><TabContent :tab="page" /></div>
    <slot />
  </aside>
</template>

<script setup>
import { provide } from "vue"

import TabContent from "@/components/shell/TabContent.vue"
import TouchHeader from "@/components/shell/touch/TouchHeader.vue"
import { IN_LIST } from "@/components/shell/touch/inList"
import { rootOf } from "@/components/shell/touch/model/roots"
import { HOME } from "@/nav/stack"
import { useI18n } from "@/utils/i18n"

/** The left of two columns: one of the session lists (`page`, a tab), with the bar of main pages in its slot. */
defineProps({ page: { type: Object, required: true } })

const { t } = useI18n()
provide(IN_LIST, true)
</script>
