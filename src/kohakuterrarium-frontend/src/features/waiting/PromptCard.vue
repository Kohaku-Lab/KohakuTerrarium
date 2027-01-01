<template>
  <section class="kt-prompt kt-v2-b flex flex-col min-h-0 rounded-[14px] border border-amber/50 shadow-lg text-warm-800 dark:text-warm-100" role="group" :aria-labelledby="item.awayAt && approval ? `${titleId} ${laterId}` : titleId" :data-test="`prompt-${item.key}`">
    <div class="shrink-0 min-h-11 flex items-center gap-2 pl-3 pr-0.5 kt-text-emphasis">
      <span class="shrink-0" :class="ASKS_SIGN" />
      <h3 :id="titleId" class="flex-1 min-w-0 py-2 kt-text-emphasis leading-[1.3125rem] font-normal"><PromptTitle :item="item" wrap /></h3>
      <button v-if="collapsible" type="button" class="w-11 h-11 pr-1.5 shrink-0 flex items-center justify-end rounded-xl text-warm-500 active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="t('touch.ask.collapse')" data-test="prompt-collapse" @click="$emit('collapse')"><span class="i-carbon-chevron-down" /></button>
    </div>
    <template v-if="approval">
      <div class="kt-prompt-body kt-v2-card kt-v2-line shrink min-h-[42px] mx-3 border !rounded-[9px] px-3 py-2" data-test="prompt-body">
        <pre :class="TEXT" data-test="prompt-head"><WholeWords :text="excerpt ? excerpt.head : approval.text" /></pre>
        <template v-if="excerpt">
          <button type="button" class="w-full flex items-center gap-2 text-left kt-text-body font-medium text-iolite dark:text-iolite-light" data-test="prompt-read" @click="guard(() => $emit('read'))"><span class="i-carbon-overflow-menu-vertical shrink-0" />{{ readLabel }}</button>
          <pre v-if="excerpt.tail" :class="TEXT" data-test="prompt-tail"><WholeWords :text="excerpt.tail" /></pre>
          <p v-else class="m-0 kt-text-body leading-5 text-coral-shadow dark:text-coral-light" data-test="prompt-card-cut">{{ t("interaction.cut") }}</p>
        </template>
      </div>
      <p v-if="item.awayAt" :id="laterId" class="shrink-0 m-0 px-3 pt-2 kt-text-caption text-warm-600 dark:text-warm-400" data-test="prompt-later">{{ t("interaction.getsLater", { machine: item.awayAt }) }}</p>
      <div ref="keysEl" class="shrink-0 flex gap-2.5 px-3 pt-2.5" :class="ready ? '' : 'opacity-60'">
        <button type="button" :class="[BUTTON, 'flex-1 border border-coral/50 text-coral-shadow dark:text-coral-light']" :aria-disabled="!ready" data-test="prompt-deny" @click="guard(() => $emit('answer', approval.deny))">{{ t("touch.ask.deny") }}</button>
        <button type="button" :class="[BUTTON, PRIMARY]" :aria-disabled="!ready" data-test="prompt-allow" @click="guard(() => $emit('answer', approval.allow))">{{ t("touch.ask.allow") }}</button>
      </div>
      <button v-if="approval.never" type="button" class="shrink-0 w-full min-h-[46px] px-3 text-left kt-text-body text-iolite dark:text-iolite-light" :class="ready ? '' : 'opacity-60'" :aria-disabled="!ready" data-test="prompt-never" @click="guard(() => $emit('answer', approval.never))">{{ t(approval.neverText) }}</button>
      <!-- A second tap on the line this card grew from lands here, and only opens the details. -->
      <button type="button" class="shrink-0 w-full min-h-[46px] flex items-center gap-2 pl-3 pr-1.5 text-left kt-text-body text-warm-600 dark:text-warm-400" data-test="prompt-details" @click="guard(() => $emit('read'))">
        <span class="flex-1 min-w-0 py-1.5 leading-5 [overflow-wrap:anywhere]">{{ approval.cwd ? t("touch.ask.runsIn", { path: pathEnd(approval.cwd, 34) }) : t("touch.ask.details") }}</span>
        <span class="i-carbon-chevron-right shrink-0" />
      </button>
    </template>
    <div v-else-if="item.message" ref="keysEl" class="kt-prompt-other min-h-0 overflow-y-auto overscroll-contain px-3 pb-3"><UIEventBlock :message="item.message" :away-at="item.awayAt" :machine="item.machine" @reply="onReply" /></div>
  </section>
</template>

<script setup>
import { computed, ref, useId } from "vue"

import { ASKS_SIGN } from "@/design/signs"
import WholeWords from "@/design/WholeWords"
import { UIEventBlock } from "@/features/chat/message/lazyBlock"
import PromptTitle from "@/features/waiting/PromptTitle.vue"
import { LONG_LINES, approvalOf, excerptOf, pathEnd } from "@/state/waiting/approval"
import { useSettledTap } from "@/state/waiting/useSettledTap"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One question that waits, to answer in place: a tool approval with the call,
 * its folder, Deny, Allow once and, where offered, Never ask again, or another prompt in its usual form. Of a
 * long call it shows the first and last lines and how many there are. Emits `answer(id, values)`, `read` for the
 * whole call and `collapse`. For a moment after it appears or changes its place its buttons do nothing, and look it.
 */
const props = defineProps({
  item: { type: Object, required: true },
  collapsible: { type: Boolean, default: false },
})
const emit = defineEmits(["answer", "read", "collapse"])
const titleId = useId()
const laterId = useId()

const BUTTON = "kt-v2-b min-h-[46px] px-3.5 rounded-[11px] kt-text-emphasis font-medium flex items-center justify-center whitespace-nowrap"
const PRIMARY = "flex-[1.7] bg-iolite text-white active:bg-iolite-shadow"
const TEXT = "m-0 font-mono kt-text-body leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]"

const { t } = useI18n()
const keysEl = ref(null)
const { ready, guard } = useSettledTap(keysEl)
const approval = computed(() => approvalOf(props.item.message))
const excerpt = computed(() => (approval.value?.long ? excerptOf(approval.value) : null))
const readLabel = computed(() => {
  const { truncated, lines } = approval.value
  if (truncated) return t("touch.ask.details")
  return lines.length > LONG_LINES ? t("touch.ask.readAll", { n: lines.length }) : t("touch.ask.readWhole")
})
const onReply = ({ actionId, values }) => guard(() => emit("answer", actionId, values))
</script>

<style scoped>
.kt-prompt {
  background: color-mix(in srgb, #d4920a 8%, var(--v2-float));
}
.kt-prompt-body {
  max-height: 32vh;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.kt-prompt-other :deep(.ui-event-card) {
  margin: 0;
}
</style>
