<template>
  <AppSheet full :depth="depth" body-class="flex flex-col" test-id="prompt-sheet" @close="$emit('close')" @back="$emit('back')">
    <template #title>
      <h2 class="flex-1 min-w-0 truncate text-[15px] text-warm-800 dark:text-warm-100 font-normal"><PromptTitle :item="item" /></h2>
    </template>
    <div v-if="!approval" class="p-4"><UIEventBlock v-if="item.message" :message="item.message" @reply="({ actionId, values }) => $emit('answer', actionId, values)" /></div>
    <template v-else>
      <p class="kt-v2-line m-0 px-4 py-2.5 border-b text-[13px] leading-5 text-warm-600 dark:text-warm-400 break-words" data-test="prompt-where">
        <template v-if="session">{{ session }}<br /></template>
        <template v-if="approval.cwd">{{ t("touch.ask.runsIn", { path: approval.cwd }) }}</template>
      </p>
      <p v-if="approval.truncated" class="m-0 px-4 pt-3 text-[13px] text-coral-shadow dark:text-coral-light" data-test="prompt-cut">{{ t("interaction.cut") }}</p>
      <ol class="kt-prompt-lines m-0 py-3 pr-4 list-none font-mono text-[13px] leading-5 text-warm-800 dark:text-warm-100" data-test="prompt-lines">
        <li v-for="(line, i) in approval.lines" :key="i">{{ line || " " }}</li>
      </ol>
      <p ref="endEl" class="m-0 px-4 pb-3 text-center text-[13px] text-warm-500" data-test="prompt-end">{{ t(approval.truncated ? "touch.ask.endCut" : "touch.ask.end") }}</p>
      <button v-if="approval.always" type="button" class="kt-v2-line shrink-0 min-h-[46px] mt-auto px-4 border-x-0 border-b-0 border-t text-sm text-iolite dark:text-iolite-light disabled:opacity-40" :disabled="!read" data-test="prompt-always" @click="guard(() => $emit('answer', approval.always))">{{ t(approval.subagent ? "touch.ask.alwaysRun" : "touch.ask.always", { tool: approval.tool }) }}</button>
    </template>
    <template v-if="approval" #footer>
      <div class="flex gap-2.5">
        <button type="button" :class="[BUTTON, 'flex-1 border border-coral/50 text-coral-shadow dark:text-coral-light']" data-test="prompt-sheet-deny" @click="guard(() => $emit('answer', approval.deny))">{{ t("touch.ask.deny") }}</button>
        <button type="button" :class="[BUTTON, 'flex-[1.7] bg-iolite text-white active:bg-iolite-shadow disabled:opacity-40']" :disabled="!read" data-test="prompt-sheet-allow" @click="guard(() => $emit('answer', approval.allow))">{{ t(read ? "touch.ask.allow" : "touch.ask.scrollFirst") }}</button>
      </div>
    </template>
  </AppSheet>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import AppSheet from "@/components/common/sheet/AppSheet.vue"
import { UIEventBlock } from "@/components/shell/touch/lazyParts"
import PromptTitle from "@/components/shell/touch/waiting/PromptTitle.vue"
import { approvalOf } from "@/components/shell/touch/waiting/approval"
import { useSettledTap } from "@/components/shell/touch/waiting/useSettledTap"
import { useI18n } from "@/utils/i18n"

/**
 * One question on the whole screen: every line of the call, numbered, with its
 * session and folder. Allow works once the last line was on the screen.
 */
const props = defineProps({
  item: { type: Object, required: true },
  session: { type: String, default: "" },
  depth: { type: Number, default: 1 },
})
defineEmits(["answer", "close", "back"])

const BUTTON = "kt-v2-b min-h-[46px] px-3 rounded-[11px] text-[15.5px] font-medium flex items-center justify-center whitespace-nowrap"

const { t } = useI18n()
const { guard } = useSettledTap()
const approval = computed(() => approvalOf(props.item.message))
const endEl = ref(null)
const read = ref(false)
let observer = null

onMounted(() => {
  if (!endEl.value) return
  observer = new IntersectionObserver((entries) => {
    if (!entries.some((entry) => entry.isIntersecting)) return
    read.value = true
    observer.disconnect()
  })
  observer.observe(endEl.value)
})
onBeforeUnmount(() => observer?.disconnect())
</script>

<style scoped>
.kt-prompt-lines {
  counter-reset: line;
}
.kt-prompt-lines li {
  position: relative;
  padding-left: 3.25rem;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.kt-prompt-lines li::before {
  counter-increment: line;
  content: counter(line);
  position: absolute;
  left: 0;
  width: 2.5rem;
  text-align: right;
  color: #8a8480;
}
</style>
