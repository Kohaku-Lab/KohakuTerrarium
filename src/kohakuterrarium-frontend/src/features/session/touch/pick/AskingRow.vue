<template>
  <section class="kt-v2-line border-b" data-test="model-asking">
    <button type="button" class="w-full min-h-14 px-4 py-2 flex items-center gap-2.5 text-left active:bg-warm-200/60 dark:active:bg-warm-800" :aria-expanded="open" data-test="asking-now" @click="open = !open">
      <span class="shrink-0 text-warm-500" :class="told.asks ? 'i-carbon-chat' : 'i-carbon-play-outline'" aria-hidden="true" />
      <span class="flex-1 min-w-0">
        <span class="block kt-text-caption text-warm-600 dark:text-warm-400 break-words">{{ t("asking.title", { name }) }}</span>
        <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100"
          >{{ now[0] }} <span class="kt-text-caption font-normal text-warm-600 dark:text-warm-400">· {{ now[1] }}</span></span
        >
      </span>
      <span class="shrink-0 text-warm-500" :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" aria-hidden="true" />
    </button>
    <AskingChoices v-if="open" class="pb-2" :name="name" :told="told" :busy="busy" :error="error" @choose="$emit('choose', $event)" @left="$emit('left')" />
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import AskingChoices from "@/features/session/asking/AskingChoices.vue"
import { nowKeys } from "@/features/session/model/useAsking"
import { useV2T } from "@/platform/i18n/sessionTexts"

/** Whether the creature `name` asks before it changes something, in one row; a tap unfolds the choices. */
const props = defineProps({
  name: { type: String, required: true },
  told: { type: Object, required: true },
  busy: { type: Boolean, default: false },
  error: { type: String, default: "" },
})
defineEmits(["choose", "left"])

const t = useV2T()
const open = ref(false)
const now = computed(() => nowKeys(props.told).map((key) => t(key)))
</script>
