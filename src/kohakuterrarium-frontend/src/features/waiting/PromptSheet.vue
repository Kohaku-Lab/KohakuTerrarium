<template>
  <AppSheet full :title="title" :depth="depth" body-class="flex flex-col" test-id="prompt-sheet" @close="$emit('close')" @back="$emit('back')">
    <template #title>
      <h2 class="flex-1 min-w-0 py-2 kt-text-emphasis leading-[1.3125rem] text-warm-800 dark:text-warm-100 font-normal"><PromptTitle :item="item" wrap /></h2>
    </template>
    <div v-if="!approval" class="p-4"><UIEventBlock v-if="item.message" :message="item.message" :away-at="item.awayAt" :machine="item.machine" @reply="({ actionId, values }) => $emit('answer', actionId, values)" /></div>
    <template v-else>
      <p class="kt-v2-line m-0 px-4 py-2.5 border-b kt-text-caption leading-5 text-warm-600 dark:text-warm-400 break-words" data-test="prompt-where">
        <template v-if="session">{{ session }}<br /></template>
        <template v-if="approval.cwd">{{ t("touch.ask.runsIn", { path: approval.cwd }) }}</template>
      </p>
      <p v-if="approval.truncated" class="m-0 px-4 pt-3 kt-text-body text-coral-shadow dark:text-coral-light" data-test="prompt-cut">{{ t("interaction.cut") }}</p>
      <ol class="kt-prompt-lines m-0 py-3 pr-4 list-none font-mono kt-text-body leading-5 text-warm-800 dark:text-warm-100" data-test="prompt-lines">
        <li v-for="(line, i) in approval.lines" :key="i" :style="{ '--hang': `${hangOf(line)}ch` }"><WholeWords :text="line || ' '" /></li>
      </ol>
      <p class="m-0 px-4 pb-3 text-center kt-text-caption text-warm-500" data-test="prompt-end">{{ t(approval.truncated ? "touch.ask.endCut" : "touch.ask.end") }}</p>
      <button v-if="approval.always" type="button" class="kt-v2-line shrink-0 min-h-[46px] mt-auto px-4 border-x-0 border-b-0 border-t kt-text-body text-iolite dark:text-iolite-light" :class="ready ? '' : 'opacity-60'" :aria-disabled="!ready" data-test="prompt-always" @click="guard(() => $emit('answer', approval.always))">{{ alwaysText(approval.subagent ? "touch.ask.alwaysRun" : "touch.ask.always", approval.covers, t, approval.at) }}</button>
      <button v-if="approval.never" type="button" class="kt-v2-line shrink-0 min-h-[46px] px-4 border-x-0 border-b-0 border-t kt-text-body text-iolite dark:text-iolite-light" :class="ready ? '' : 'opacity-60'" :aria-disabled="!ready" data-test="prompt-never" @click="guard(() => $emit('answer', approval.never))">{{ t(approval.neverText) }}</button>
    </template>
    <template v-if="approval" #footer>
      <p v-if="item.awayAt" class="m-0 mb-2 kt-text-caption text-warm-600 dark:text-warm-400" data-test="prompt-sheet-later">{{ t("interaction.getsLater", { machine: item.awayAt }) }}</p>
      <div ref="keysEl" class="flex gap-2.5" :class="ready ? '' : 'opacity-60'">
        <button type="button" :class="[BUTTON, 'flex-1 border border-coral/50 text-coral-shadow dark:text-coral-light']" :aria-disabled="!ready" data-test="prompt-sheet-deny" @click="guard(() => $emit('answer', approval.deny))">{{ t("touch.ask.deny") }}</button>
        <button type="button" :class="[BUTTON, 'flex-[1.7] bg-iolite text-white active:bg-iolite-shadow']" :aria-disabled="!ready" data-test="prompt-sheet-allow" @click="guard(() => $emit('answer', approval.allow))">{{ t("touch.ask.allow") }}</button>
      </div>
    </template>
  </AppSheet>
</template>

<script setup>
import { computed, ref } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import WholeWords from "@/design/WholeWords"
import { UIEventBlock } from "@/features/chat/message/lazyBlock"
import PromptTitle from "@/features/waiting/PromptTitle.vue"
import { alwaysText, approvalOf, askOf, deedOf } from "@/state/waiting/approval"
import { shownWho } from "@/state/waiting/shownWho"
import { useSettledTap } from "@/state/waiting/useSettledTap"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One question on the whole screen: every line of the call, numbered, with its
 * session and folder.
 */
const props = defineProps({
  item: { type: Object, required: true },
  session: { type: String, default: "" },
  depth: { type: Number, default: 1 },
})
defineEmits(["answer", "close", "back"])

const BUTTON = "kt-v2-b min-h-[46px] px-3 rounded-[11px] kt-text-emphasis font-medium flex items-center justify-center whitespace-nowrap"

const { t } = useI18n()
const keysEl = ref(null)
const { ready, guard } = useSettledTap(keysEl)
// The rest of a long line stands two letters further in than its beginning.
const hangOf = (line) => Math.min(line.search(/\S|$/), 12) + 2
const approval = computed(() => approvalOf(props.item.message))
const title = computed(() => {
  const ask = askOf(props.item)
  const deed = ask?.tool ? deedOf(ask, t) : ""
  return [shownWho(props.item), t(deed ? "touch.ask.wantsTo" : ask?.tool ? "touch.ask.wantsToRun" : ask ? "touch.ask.asksYou" : "touch.ask.waits"), deed || ask?.tool].filter(Boolean).join(" ")
})
</script>

<style scoped>
.kt-prompt-lines {
  counter-reset: line;
}
.kt-prompt-lines li {
  position: relative;
  padding-left: calc(3.25rem + var(--hang));
  text-indent: calc(-1 * var(--hang));
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.kt-prompt-lines li::before {
  counter-increment: line;
  content: counter(line);
  position: absolute;
  left: 0;
  width: 2.5rem;
  text-indent: 0;
  text-align: right;
  color: var(--kt-color-warm-500);
}
</style>
