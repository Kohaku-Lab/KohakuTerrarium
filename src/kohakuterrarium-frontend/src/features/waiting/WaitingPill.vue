<template>
  <button v-if="count" type="button" class="kt-waiting-pill h-11 shrink-0 mr-3 flex items-center" :class="{ 'tight:mr-1': short }" :aria-label="t('touch.waiting.open', { n: count })" data-test="waiting-pill" @click="openWaiting">
    <span class="kt-v2-b round-right h-[30px] pl-2 pr-[11px] rounded-full border kt-text-body font-semibold inline-flex items-center gap-1.5 whitespace-nowrap" :class="held ? 'border-amber/45 bg-amber/16 text-amber-shadow dark:text-amber-light' : 'kt-v2-edge text-warm-700 dark:text-warm-200'"
      ><span :class="held ? ASKS_SIGN : OPEN_SIGN" /><span v-if="held" :class="{ 'tight:hidden': short }">{{ t("touch.waiting.pill", { n: count }) }}</span
      ><span v-if="!held || short" :class="{ 'hidden tight:inline': held }">{{ count }}</span></span
    >
  </button>
</template>

<script setup>
import { computed } from "vue"

import { ASKS_SIGN, OPEN_SIGN } from "@/design/signs"
import { isPatient } from "@/features/questions/model"
import { openCount } from "@/features/waiting/model"
import { useWaiting } from "@/features/waiting/useWaiting"
import { useI18n } from "@/platform/i18n/i18n"

/** How many decisions are open for the user in all sessions, in amber while someone stands still for one; opens the sheet that lists them, or the only one when it can be answered nowhere but in its session. Not drawn at zero. `short` leaves the sign and the number where there is little width. */
const props = defineProps({ except: { type: Function, default: null }, short: { type: Boolean, default: false } })

const { t } = useI18n()
const waiting = useWaiting()
const shown = computed(() => waiting.all.value.filter((item) => !props.except?.(item)))
const count = computed(() => openCount(shown.value))
const held = computed(() => shown.value.some((item) => !isPatient(item)))

function openWaiting() {
  const [only, ...others] = shown.value
  if (only && !others.length && !only.message && !waiting.unsent.value.length) void waiting.show(only)
  else waiting.open.value = true
}
</script>
