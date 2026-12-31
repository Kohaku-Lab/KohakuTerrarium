<template>
  <div class="flex flex-col gap-3 empty:hidden">
    <p v-if="error" class="m-0 kt-text-caption text-coral-shadow dark:text-coral-light">{{ error }}</p>
    <template v-if="usage?.status === 'ok'">
      <div class="grid grid-cols-2 tight:grid-cols-1 gap-x-8 gap-y-3">
        <UsageWindow v-for="(window, i) in usage.windows" :key="i" :label="labelOf(window)" :window="window" />
      </div>
      <p v-if="asOf" data-measured class="m-0 kt-text-caption text-warm-500">{{ asOf }}</p>
      <ResetCards v-if="usage.reset_cards?.length" :cards="usage.reset_cards" :using-id="usingId" @use="emit('use', $event)" />
    </template>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

import ResetCards from "./ResetCards.vue"
import { formatDateTime, windowLabel } from "./usageFormat"
import UsageWindow from "./UsageWindow.vue"

/** What is left of a subscription, as windows; nothing when nothing is known. Figures that came with an answer, and those of before a failed refresh (`stale`), say how old they are. Emits `use` with a card that refills them. */
const props = defineProps({
  usage: { type: Object, default: null },
  error: { type: String, default: "" },
  stale: { type: Boolean, default: false },
  usingId: { type: String, default: "" },
})
const emit = defineEmits(["use"])

const { t } = useI18n()

function labelOf({ name, minutes }) {
  if (!name) return windowLabel(minutes, t)
  return minutes ? `${name} · ${windowLabel(minutes, t)}` : name
}

const asOf = computed(() => {
  const { windows = [], captured_at: at } = props.usage || {}
  const isOld = props.stale || windows.some((window) => window.measured_at)
  return isOld ? t("providers.usage.asOf", { value: formatDateTime(at, "compact") }) : ""
})
</script>
