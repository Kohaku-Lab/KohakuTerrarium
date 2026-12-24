<template>
  <button v-if="count" type="button" class="h-11 shrink-0 mr-3 flex items-center" :aria-label="t('touch.waiting.open', { n: count })" data-test="waiting-pill" @click="waiting.open.value = true">
    <span class="kt-v2-b round-right h-[30px] pl-2 pr-[11px] rounded-full border border-amber/45 bg-amber/16 kt-text-body font-semibold text-amber-shadow dark:text-amber-light inline-flex items-center gap-1.5 whitespace-nowrap"><span class="i-carbon-warning-alt" />{{ t("touch.waiting.pill", { n: count }) }}</span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { openCount } from "@/features/shell/waiting/model"
import { useWaiting } from "@/features/shell/waiting/useWaiting"
import { useI18n } from "@/platform/i18n/i18n"

/** How many decisions wait for the user in all sessions; opens the sheet that lists them. Not drawn at zero. */
const props = defineProps({ except: { type: Function, default: null } })

const { t } = useI18n()
const waiting = useWaiting()
const count = computed(() => openCount(waiting.items.value.filter((item) => !props.except?.(item))))
</script>
