<template>
  <div class="kt-tap kt-v2 kt-v2-canvas h-full flex flex-col overflow-hidden" data-test="symbiont-page">
    <header class="kt-v2-chrome kt-v2-edge shrink-0 border-b px-4 sm:px-6 py-3 flex items-center gap-3">
      <GuestMark class="kt-text-h2" />
      <div class="flex-1 min-w-0">
        <h1 v-if="!isCompact" class="m-0 truncate kt-text-emphasis leading-[1.375rem] font-semibold text-warm-800 dark:text-warm-100">{{ name }}</h1>
        <p class="m-0 kt-text-body text-warm-600 dark:text-warm-400" data-test="symbiont-state">{{ stateText }}</p>
      </div>
      <button v-if="symbiont?.here && !symbiont.left" type="button" class="shrink-0 h-9 px-3 rounded-lg kt-text-body text-warm-700 dark:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="t('guests.elsewhere')" data-test="symbiont-stop" @click="act(symbiontsAPI.say(id, t('guests.stopText')))">{{ t("guests.stop") }}</button>
      <button v-if="symbiont" type="button" class="shrink-0 h-9 px-3 rounded-lg kt-text-body text-coral-shadow dark:text-coral-light hover:bg-coral/10 disabled:opacity-40" :disabled="ending" data-test="symbiont-end" @click="end">{{ t(symbiont.left ? "symbionts.forget" : "guests.remove") }}</button>
    </header>
    <div class="flex-1 min-h-0 flex">
      <div class="flex-1 min-w-0 flex flex-col">
        <details v-if="isCompact && work.length" class="kt-v2-panel kt-v2-edge shrink-0 max-h-[50%] overflow-y-auto border-b px-4 kt-text-body text-warm-700 dark:text-warm-200" data-test="symbiont-work-fold">
          <summary class="cursor-pointer min-h-11 flex items-center gap-2"><span class="i-carbon-list" />{{ t("symbionts.workCount", { n: symbiont?.open_work ?? 0 }) }}<span class="ml-auto i-carbon-chevron-down" /></summary>
          <WorkList :items="work" bare class="pb-2" />
        </details>
        <div ref="scroller" class="flex-1 min-h-0 overflow-y-auto overscroll-contain px-4 sm:px-6 py-4" @scroll.passive="follow" @load.capture="toEnd">
          <div class="max-w-3xl mx-auto">
            <button v-if="more" type="button" class="block mx-auto min-h-9 px-3 kt-text-body text-iolite dark:text-iolite-light hover:underline" data-test="symbiont-older" @click="loadOlder">{{ t("symbionts.older") }}</button>
            <ul class="m-0 p-0 list-none">
              <template v-for="(entry, i) in entries" :key="entry.seq">
                <li v-if="i === 0 || dayOf(entry) !== dayOf(entries[i - 1])" class="pt-3 pb-1 kt-text-caption font-medium text-warm-600 dark:text-warm-400">{{ dayOf(entry) }}</li>
                <TimelineRow :entry="entry" :titles="titles" :question="messages[entry.id]" @open="openSession" @answer="answer" />
              </template>
            </ul>
            <div class="flex flex-col"><UnheardNote :name="name" :row="symbiont" /></div>
            <p v-if="loaded && !entries.length" class="m-0 py-3 kt-text-body text-warm-600 dark:text-warm-400">{{ t("symbionts.empty") }}</p>
            <p v-if="error" class="m-0 my-3 kt-text-body text-coral-shadow dark:text-coral-light break-words" role="alert">{{ error }}</p>
          </div>
        </div>
        <div v-if="symbiont && !symbiont.left" class="kt-v2-chrome kt-v2-edge shrink-0 border-t px-4 sm:px-6 py-2.5">
          <SymbiontComposer :id="id" class="max-w-3xl mx-auto" :placeholder="t(symbiont.waiting ? 'symbionts.write' : 'guests.placeholder', { name })" :say="say" />
        </div>
      </div>
      <QuestionPane v-if="whole" :key="whole.message.payload.question_id" v-bind="whole" :compact="isCompact" @answer="answer" @close="closeWhole" />
      <aside v-else-if="!isCompact && work.length" class="kt-v2-panel kt-v2-edge w-72 shrink-0 border-l overflow-y-auto px-4 py-5"><WorkList :items="work" /></aside>
    </div>
  </div>
</template>

<script setup>
import { useResizeObserver } from "@vueuse/core"
import { computed, nextTick, ref, watch } from "vue"

import GuestMark from "@/design/marks/GuestMark.vue"
import UnheardNote from "@/features/symbionts/guests/UnheardNote.vue"
import { useDensity } from "@/platform/device/useDensity"
import { symbiontsAPI } from "@/features/symbionts/api"
import { presenceText } from "@/features/symbionts/model/presence"
import QuestionPane from "@/features/symbionts/page/QuestionPane.vue"
import SymbiontComposer from "@/features/symbionts/page/SymbiontComposer.vue"
import TimelineRow from "@/features/symbionts/page/TimelineRow.vue"
import WorkList from "@/features/symbionts/page/WorkList.vue"
import { useQuestions } from "@/features/symbionts/page/useQuestions"
import { useForget } from "@/features/symbionts/store/useForget"
import { useSymbiont } from "@/features/symbionts/store/useSymbiont"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"
import { dateText } from "@/platform/time/dateText"

/** An outside agent that manages KT: what was said and done, in one timeline, and a box to write to it. */
const props = defineProps({ id: { type: String, required: true } })
const emit = defineEmits(["gone"])

const { t, locale } = useI18n()
const { isCompact } = useDensity()
const tabs = useTabsStore()
const conversations = useConversationsStore()
const { symbiont, entries: known, more, work, loaded, error, look, older, act } = useSymbiont(props.id)
const { entries, messages, whole, close: closeWhole, answer } = useQuestions(props.id, { symbiont, entries: known, look })
const forget = useForget()

const name = computed(() => symbiont.value?.name || "")
const stateText = computed(() => (symbiont.value ? `${t("symbionts.manages")} · ${presenceText(symbiont.value, t, locale.value)}` : ""))
// The titles of the sessions it started, for the entries that only have a name.
const titles = computed(() => Object.fromEntries(entries.value.filter((e) => e.session && e.title).map((e) => [e.session, e.title])))
const dayOf = (entry) => dateText(new Date(entry.at * 1000), { weekday: "long", month: "long", day: "numeric" })

// The newest entry stays in view until the user scrolls up.
const scroller = ref(null)
let atEnd = true
function follow() {
  const el = scroller.value
  atEnd = el.scrollHeight - el.scrollTop - el.clientHeight < 48
}
function toEnd() {
  if (atEnd && scroller.value) scroller.value.scrollTop = scroller.value.scrollHeight
}
watch(entries, async () => {
  await nextTick()
  toEnd()
})
// Pictures load later, and what is attached makes the box below higher.
useResizeObserver(scroller, toEnd)
async function loadOlder() {
  const el = scroller.value
  const below = el.scrollHeight - el.scrollTop
  atEnd = false
  await act(older())
  await nextTick()
  el.scrollTop = el.scrollHeight - below
}

function say(text, files) {
  atEnd = true
  return act(symbiontsAPI.say(props.id, text, files))
}

/** Open a session it worked in: the live one, else what was saved of it. */
function openSession(session) {
  const live = conversations.liveRows.find((row) => row.saved_name === session)
  if (live) return conversations.openSurface(live, "chat")
  tabs.openTab({ kind: "session-viewer", id: `session:${session}`, name: session })
}

const ending = ref(false)
/** End its stay; of one that has left, delete the record. */
async function end() {
  const one = symbiont.value
  if (one.left) {
    forget(one, () => tabs.openTab({ kind: "symbiont", id: `symbiont:${one.id}`, name: one.name }))
    return emit("gone")
  }
  ending.value = true
  await act(symbiontsAPI.end(props.id))
  ending.value = false
}
</script>
