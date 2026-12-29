<template>
  <button v-if="text" type="button" class="kt-tap-around self-start max-w-full flex items-start gap-1.5 text-left kt-text-caption text-warm-600 dark:text-warm-400 hover:text-warm-800 dark:hover:text-warm-200" :aria-expanded="open" data-test="gem-steps" @click="$emit('toggle')">
    <span class="min-w-0 break-words">{{ text }}</span
    ><span :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" class="mt-[0.2em] shrink-0" />
  </button>
</template>

<script setup>
import { computed } from "vue"

import { stepsText } from "@/features/gems/model/steps"
import { useI18n } from "@/platform/i18n/i18n"

/** What a Gems did in a turn, in one line that opens to the calls. */
const props = defineProps({ calls: { type: Array, required: true }, open: { type: Boolean, default: false } })
defineEmits(["toggle"])
const { t } = useI18n()
// The one that runs now is told below the conversation.
const text = computed(() =>
  stepsText(
    props.calls.filter((call) => call.status !== "running"),
    t,
  ),
)
</script>
