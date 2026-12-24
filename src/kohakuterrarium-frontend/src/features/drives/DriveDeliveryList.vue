<template>
  <div class="flex flex-col gap-1.5">
    <div v-if="!deliveries.length" class="kt-text-caption text-warm-400 italic py-2">{{ t("delivery.none") }}</div>
    <div v-for="d in ordered" :key="d.delivery_id" class="rounded border px-2 py-1.5 kt-text-caption flex flex-col gap-1" :class="rowClass(d)">
      <div class="flex items-center gap-2">
        <span :class="[stateDisplay(d.state).icon, stateDisplay(d.state).text, 'shrink-0']" />
        <span class="font-medium" :class="stateDisplay(d.state).text">{{ words.word("delivery", d.state) }}</span>
        <span v-if="d.attempt > 1" class="text-warm-400">{{ t("delivery.attempt", { n: d.attempt }) }}</span>
        <span v-if="d.reason" class="text-warm-400">· {{ words.word("reason", d.reason) }}</span>
        <span class="flex-1" />
        <span class="text-warm-400 font-mono">{{ ago(d.acknowledged_at || d.admitted_at || d.claimed_at || d.created_at) }}</span>
      </div>
      <div v-if="d.last_error" class="text-coral font-mono break-words">{{ d.last_error }}</div>
      <div v-if="d.state === 'dead_letter'" class="flex items-center gap-2">
        <span class="text-coral">{{ t("delivery.exhausted") }}</span>
        <span class="flex-1" />
        <el-button v-if="canReplay" size="small" type="warning" plain :loading="replaying === d.delivery_id" @click="$emit('replay', d.delivery_id)">{{ t("delivery.replay") }}</el-button>
        <span v-else class="text-warm-400 italic">{{ t("delivery.needsAdmin") }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useDriveText } from "@/features/drives/store/useDriveText"
import { useNow } from "@/platform/time/useNow"

const props = defineProps({
  deliveries: { type: Array, default: () => [] },
  canReplay: { type: Boolean, default: false },
  replaying: { type: String, default: null },
})

defineEmits(["replay"])

const words = useDriveText()
const { t } = words
const now = useNow(10000)
const ago = (time) => words.ago(time, now.value)

// Newest first — created_at descending, falling back to insertion order.
const ordered = computed(() =>
  [...props.deliveries].sort((a, b) => {
    const ta = Date.parse(a.created_at || "") || 0
    const tb = Date.parse(b.created_at || "") || 0
    return tb - ta
  }),
)

const STATE_DISPLAY = {
  pending: { icon: "i-carbon-time", text: "text-warm-500" },
  claimed: { icon: "i-carbon-in-progress", text: "text-sapphire dark:text-sapphire-light" },
  admitted: { icon: "i-carbon-delivery", text: "text-sapphire dark:text-sapphire-light" },
  acknowledged: { icon: "i-carbon-checkmark", text: "text-sage" },
  retry_wait: { icon: "i-carbon-renew", text: "text-amber-shadow dark:text-amber-light" },
  dead_letter: { icon: "i-carbon-warning-square", text: "text-coral" },
  superseded: { icon: "i-carbon-subtract-alt", text: "text-warm-400" },
}

function stateDisplay(state) {
  return STATE_DISPLAY[state] || { icon: "i-carbon-help", text: "text-warm-500" }
}

function rowClass(d) {
  if (d.state === "dead_letter") return "border-coral/40 bg-coral/5"
  if (d.state === "retry_wait") return "border-amber/40 bg-amber/5"
  return "border-warm-200 dark:border-warm-700"
}
</script>
