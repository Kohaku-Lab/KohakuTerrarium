<template>
  <header class="kt-v2 kt-tap kt-v2-chrome kt-v2-line shrink-0 min-h-12 flex items-center border-b px-1" data-region :data-test="testId">
    <button v-if="!root" type="button" class="-ml-1.5 w-11 h-12 shrink-0 flex items-center justify-center rounded-xl text-warm-600 dark:text-warm-300 active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="t('common.back')" data-test="touch-back" @click="$emit('back')"><span class="i-carbon-chevron-left text-xl" /></button>
    <slot name="title">
      <div class="flex-1 min-w-0 flex flex-col justify-center px-1.5" :class="root ? 'pl-3' : ''">
        <h1 class="truncate text-base leading-5 font-semibold text-warm-800 dark:text-warm-100" data-test="touch-title">{{ title }}</h1>
        <p v-if="sub" class="truncate text-[12.5px] leading-4 text-warm-600 dark:text-warm-400">{{ sub }}</p>
      </div>
    </slot>
    <slot name="actions" />
    <component :is="HeaderPill" v-if="HeaderPill && pill && !elsewhere" :except="pillExcept" />
  </header>
</template>

<script setup>
import { computed, inject } from "vue"

import { HEADER_PILL } from "@/features/shell/touch/headerPill"
import { IN_LIST } from "@/features/shell/touch/inList"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The one header of a touch page: Back (not on a `root` page), what the page
 * is, its actions, and the pill of the shell: how many decisions wait for the user anywhere.
 * `pillExcept` leaves out the ones the page itself already shows. With two
 * columns only the left one has that number.
 */
defineProps({
  title: { type: String, default: "" },
  sub: { type: String, default: "" },
  root: { type: Boolean, default: false },
  pill: { type: Boolean, default: true },
  pillExcept: { type: Function, default: null },
  testId: { type: String, default: "touch-header" },
})
defineEmits(["back"])

const { t } = useI18n()
const { columns } = useShellKind()
const HeaderPill = inject(HEADER_PILL, null)
const inList = inject(IN_LIST, false)
const elsewhere = computed(() => columns.value === 2 && !inList)
</script>
