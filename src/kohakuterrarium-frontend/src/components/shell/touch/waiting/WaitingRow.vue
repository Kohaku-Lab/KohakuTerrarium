<template>
  <button type="button" class="kt-v2-line w-full min-h-14 flex items-center gap-3 px-4 py-2 border-x-0 border-t-0 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`waiting-row-${item.key}`">
    <span class="i-carbon-warning-alt text-[17px] text-amber shrink-0" />
    <span class="flex-1 min-w-0">
      <span class="block truncate text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100"><PromptTitle :item="item" /></span>
      <span v-if="line" class="block truncate text-[13px] leading-[18px] text-warm-600 dark:text-warm-400" :class="ask?.tool ? 'font-mono !text-[12.5px]' : ''">{{ line }}</span>
    </span>
    <span v-if="more" class="shrink-0 text-[13px] font-semibold text-amber-shadow dark:text-amber-light" :aria-label="t('touch.waiting.open', { n: more + 1 })" data-test="waiting-more">+{{ more }}</span>
    <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
  </button>
</template>

<script setup>
import { computed } from "vue"

import PromptTitle from "@/components/shell/touch/waiting/PromptTitle.vue"
import { askOf } from "@/components/shell/touch/waiting/approval"
import { openCount } from "@/components/shell/touch/waiting/model"
import { useI18n } from "@/utils/i18n"

/** One waiting question as a row: who asks for what, and the start of it, or its session when only who waits is known; "+2" says how many more the same creature asks. */
const props = defineProps({ item: { type: Object, required: true }, session: { type: String, default: "" } })
const { t } = useI18n()
const more = computed(() => openCount([props.item]) - 1)
const ask = computed(() => askOf(props.item))
const line = computed(() => ask.value?.text || (props.session === props.item.who ? "" : props.session))
</script>
