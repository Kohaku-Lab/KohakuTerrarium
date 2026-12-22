<template>
  <AppSheet :title="title.label.value || digest?.title || session.name" test-id="lab-session-sheet" @close="$emit('close')">
    <p class="m-0 px-4 py-3 text-[15px] leading-6 whitespace-pre-wrap break-words" :class="digest?.summary ? 'text-warm-800 dark:text-warm-100' : 'text-warm-500'" data-test="lab-sheet-summary">{{ digest?.summary || t("lab.session.noSummary") }}</p>
    <template v-if="session.savedName">
      <button type="button" class="kt-v2-line w-full min-h-11 flex items-center gap-2 px-4 border-x-0 border-b-0 border-t text-left text-sm text-warm-700 dark:text-warm-200 active:bg-warm-200/60 dark:active:bg-warm-800" :aria-expanded="quoteOpen" data-test="lab-sheet-quote" @click="quoteOpen = !quoteOpen"><span :class="quoteOpen ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right'" class="text-warm-400" />{{ quoteOpen ? t("lab.history.hideQuote") : t("lab.history.showQuote") }}</button>
      <div v-if="quoteOpen" class="px-4 pb-3"><HistoryQuote :session-key="session.savedName" :limit="3" /></div>
    </template>
    <button type="button" :class="ROW" data-test="lab-sheet-open" @click="run('open')"><span class="i-carbon-chat text-[17px] text-warm-500" />{{ t("lab.session.open") }}</button>
    <button v-if="session.savedName" type="button" :class="ROW" data-test="lab-sheet-rename" @click="renameSession(t, session.savedName, title.label.value)"><span class="i-carbon-edit text-[17px] text-warm-500" />{{ t("lab.history.rename") }}</button>
    <button type="button" :class="[ROW, '!text-coral-shadow dark:!text-coral-light']" data-test="lab-sheet-stop" @click="run('stop')"><span class="i-carbon-stop-filled-alt text-[17px]" />{{ t("touch.session.stop") }}</button>
  </AppSheet>
</template>

<script setup>
import { ref } from "vue"

import AppSheet from "@/components/common/sheet/AppSheet.vue"
import HistoryQuote from "@/components/shell/history/HistoryQuote.vue"
import { renameSession } from "@/components/shell/history/sessionLabelActions"
import { useSessionTitle } from "@/composables/useSessionTitle"
import { useI18n } from "@/utils/i18n"

/** What a running session is about, its latest messages on demand, and open, rename or stop it. */
const props = defineProps({ session: { type: Object, required: true }, digest: { type: Object, default: null } })
const emit = defineEmits(["close", "open", "stop"])

const ROW = "kt-v2-line w-full min-h-[52px] flex items-center gap-3 px-4 border-x-0 border-b-0 border-t text-left text-[15.5px] text-warm-800 dark:text-warm-100 active:bg-warm-200/60 dark:active:bg-warm-800"
const { t } = useI18n()
const quoteOpen = ref(false)
const title = useSessionTitle({ target: () => props.session.id })

function run(action) {
  emit(action)
  emit("close")
}
</script>
