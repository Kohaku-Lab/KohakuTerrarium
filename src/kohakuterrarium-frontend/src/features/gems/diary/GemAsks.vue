<template>
  <section v-if="asks.length" data-test="gem-asks">
    <h2 class="m-0 mb-1.5 kt-text-micro font-semibold tracking-[0.05em] text-warm-600 dark:text-warm-400">{{ t("question.list") }}</h2>
    <div class="kt-v2-card kt-v2-b border !rounded-lg overflow-hidden">
      <button v-for="item in asks" :key="item.key" type="button" class="kt-v2-line w-full min-h-11 flex items-center gap-3 px-3 py-2 border-x-0 border-t-0 border-b last:border-b-0 text-left hover:bg-warm-200/60 dark:hover:bg-warm-800 active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`gem-ask-${item.key}`" @click="show(item)">
        <span class="kt-text-title shrink-0" :class="ASKS_SIGN" />
        <span class="flex-1 min-w-0 kt-text-body leading-[1.3125rem] text-warm-800 dark:text-warm-100 break-words">{{ askOf(item)?.text || t("touch.ask.waits") }}</span>
        <span class="shrink-0 kt-text-caption text-warm-600 dark:text-warm-400">{{ whenLabel(askedAt(item), t) }}</span>
        <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
      </button>
    </div>
  </section>
</template>

<script setup>
import { computed } from "vue"

import { ASKS_SIGN } from "@/design/signs"
import { whenLabel } from "@/state/sessions/saved/historyRows"
import { askOf } from "@/state/waiting/approval"
import { askedAt } from "@/features/waiting/model"
import { useWaiting } from "@/features/waiting/useWaiting"
import { useI18n } from "@/platform/i18n/i18n"

/** What a Gem asked its user and still waits for; each row leads to its card in the conversation. */
const props = defineProps({ session: { type: String, default: "" } })
const emit = defineEmits(["shown"])

const { t } = useI18n()
const waiting = useWaiting()
function show(item) {
  emit("shown")
  void waiting.show(item)
}
const asks = computed(() => (props.session ? waiting.all.value.filter((item) => [item.sessionId, item.scope].includes(props.session)) : []))
</script>
