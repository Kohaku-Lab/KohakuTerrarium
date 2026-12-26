<template>
  <aside :aria-label="title" class="kt-v2 kt-v2-edge relative min-w-0 flex flex-col overflow-hidden border-r pl-[env(safe-area-inset-left)] box-border" data-beside-pages data-test="touch-list">
    <TouchHeader v-if="studio || page.id !== HOME" :title="title" root :pill-except="isHere" test-id="touch-list-header" />
    <div v-if="studio" class="flex-1 min-h-0 overflow-y-auto overscroll-contain pr-3 pt-2 pb-4"><StudioRailNav /></div>
    <div v-else class="flex-1 min-h-0 flex flex-col overflow-hidden"><TabContent :tab="page" /></div>
    <PhoneLayoutReturn class="[@media(max-height:480px)]:hidden" />
    <slot />
    <div v-if="grip" class="absolute z-2 top-0 right-0 h-full w-[4px] cursor-col-resize hover:bg-iolite/30 focus-visible:bg-iolite-mark focus-visible:outline-none" :class="dragging ? 'bg-iolite/50' : ''" :aria-label="t('grip.width', { name: title })" :aria-description="t('grip.hint')" data-test="touch-list-grip" v-bind="grip" />
  </aside>
</template>

<script setup>
import { computed, provide } from "vue"

import { StudioRailNav } from "@/features/studio/app/useOpenStudio"
import PhoneLayoutReturn from "@/features/shell/macro/PhoneLayoutReturn.vue"
import TabContent from "@/features/shell/tabs/strip/TabContent.vue"
import TouchHeader from "@/features/phone/TouchHeader.vue"
import { IN_LIST } from "@/features/phone/inList"
import { STUDIO_ROOT, rootOf } from "@/features/shell/touch/roots"
import { useWaiting } from "@/features/waiting/useWaiting"
import { HOME } from "@/platform/navigation/stack"
import { useI18n } from "@/platform/i18n/i18n"

/** The left of two columns: one of the session lists (`page`, a tab) or what `studio` has, with the bar of main pages in its slot; `grip` moves its edge. */
const props = defineProps({
  page: { type: Object, required: true },
  studio: { type: Boolean, default: false },
  grip: { type: Object, default: null },
  dragging: { type: Boolean, default: false },
})

const { t } = useI18n()
const { isHere } = useWaiting()
const title = computed(() => t((props.studio ? STUDIO_ROOT : rootOf(props.page.id)).label))
provide(IN_LIST, true)
</script>
