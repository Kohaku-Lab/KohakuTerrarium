<template>
  <div>
    <section v-for="{ sessionId, chat } in waiting.unsent.value" :key="sessionId" class="px-4 pb-3 flex flex-col gap-1.5" data-test="waiting-unsent">
      <p class="m-0 kt-text-body text-warm-600 dark:text-warm-400 truncate">{{ waiting.sessionName(sessionId) }}</p>
      <AnswersOut :chat="chat" />
    </section>
    <section v-for="group in groups" :key="group.id" class="pb-3" :data-test="`waiting-group-${group.id}`">
      <button v-if="group.titled" type="button" class="w-full min-h-11 flex items-center gap-2 px-4 border-0 bg-transparent text-left kt-text-body text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800" data-test="waiting-session" @click="waiting.show(group.items[0])">
        <span class="flex-1 min-w-0 truncate">{{ group.name }}</span>
        <span class="shrink-0 whitespace-nowrap text-iolite dark:text-iolite-light">{{ t("touch.waiting.goTo") }}</span>
      </button>
      <template v-for="item in group.items" :key="item.key">
        <div v-if="isAsked(item.message)" class="mx-3 mb-3" :data-test="`waiting-question-${item.key}`">
          <p class="m-0 flex gap-2 kt-text-caption text-warm-600 dark:text-warm-400">
            <PromptTitle class="flex-1" :item="item" /><span class="shrink-0" data-test="waiting-since">{{ whenLabel(askedAt(item), t) }}</span>
          </p>
          <SinceAsked v-if="since[item.key]" class="mt-1" :now="since[item.key]" />
          <UIEventBlock :message="item.message" :away-at="item.awayAt" :machine="item.machine" @reply="({ actionId, values }) => $emit('answer', item, actionId, values)" />
        </div>
        <PromptCard v-else-if="item.message" class="mx-3 mb-3" :item="item" @read="$emit('read', item)" @answer="(id, values) => $emit('answer', item, id, values)" />
        <StoppedDrive v-else-if="item.drive && item.row.is_live" class="mx-3 mb-3" :session-id="item.sessionId" :drive="item.drive" @decided="waiting.decided">
          <PromptTitle class="flex-1" :item="item" /><span class="shrink-0" data-test="waiting-since">{{ whenLabel(askedAt(item), t) }}</span>
        </StoppedDrive>
        <div v-else-if="item.cutOff" class="flex items-stretch">
          <WaitingRow class="flex-1 min-w-0" :item="item" beside @click="waiting.show(item)" />
          <span class="kt-v2-line shrink-0 flex items-center pl-1 pr-4 border-x-0 border-t-0 border-b">
            <button type="button" class="min-h-11 sm:min-h-8 px-3 border-0 rounded-md bg-iolite text-white kt-text-body font-medium hover:bg-iolite-shadow disabled:opacity-60" :disabled="going.has(item.key)" :data-test="`waiting-go-on-${item.key}`" @click="guard(() => goOn(item))">{{ t("node.goOn") }}</button>
          </span>
        </div>
        <div v-else class="flex items-stretch">
          <WaitingRow class="flex-1 min-w-0" :item="item" :now="since[questionId(item)]" :beside="!!questionId(item)" @click="waiting.show(item)" />
          <button v-if="questionId(item)" type="button" class="kt-v2-line shrink-0 min-w-11 pl-3 pr-4 border-x-0 border-t-0 border-b bg-transparent kt-text-body text-warm-600 dark:text-warm-300 hover:text-warm-800 dark:hover:text-warm-100 active:bg-warm-200/60 dark:active:bg-warm-800" :title="t('question.no')" :data-test="`waiting-decline-${item.key}`" @click="guard(() => waiting.decline(item))">{{ t("question.notNeeded") }}</button>
        </div>
      </template>
    </section>
  </div>
</template>

<script setup>
import { computed, reactive } from "vue"

import AnswersOut from "@/features/questions/AnswersOut.vue"
import { provideQuestionHost } from "@/features/questions/questionHost"
import { isAsked } from "@/features/questions/model"
import { whenLabel } from "@/features/history/list/historyRows"
import { UIEventBlock } from "@/features/chat/message/lazyBlock"
import PromptCard from "@/features/shell/waiting/PromptCard.vue"
import PromptTitle from "@/features/shell/waiting/PromptTitle.vue"
import SinceAsked from "@/features/shell/waiting/SinceAsked.vue"
import WaitingRow from "@/features/shell/waiting/WaitingRow.vue"
import { askedAt, bySession, shownWho } from "@/features/shell/waiting/model"
import { questionId, useSinceAsked } from "@/features/shell/waiting/sinceAsked"
import { useSettledTap } from "@/features/shell/waiting/useSettledTap"
import { useWaiting } from "@/features/shell/waiting/useWaiting"
import { useI18n } from "@/platform/i18n/i18n"
import { lazyView } from "@/platform/pageVersion/lazyView"

/**
 * Everything that is open for the user, by session, those someone stands still for first.
 * What this window follows is answered here (`answer(item, id, values)`; `read(item)` for a
 * whole call), the rest leads to its session or is declined from here. What a restart cut
 * off goes on from here, all creatures of its session at once. A proposal says
 * when its work is in already or gone. Answers that are not sent yet stand first.
 */
defineEmits(["answer", "read"])

const StoppedDrive = lazyView(() => import("@/features/drives/StoppedDrive.vue"))

const { t } = useI18n()
const waiting = useWaiting()
const since = useSinceAsked(waiting.all)
const { guard } = useSettledTap()
// Those whose creatures were just told to go on.
const going = reactive(new Set())
async function goOn(item) {
  going.add(item.key)
  await waiting.goOn(item)
  going.delete(item.key)
}
// A row leads there by itself; it needs the line only when that says more.
const groups = computed(() =>
  bySession(waiting.all.value).map(({ id, items }) => {
    const said = waiting.sessionName(id)
    const name = items.every((item) => shownWho(item) === said) ? "" : said
    // An agent outside KT has no session to open.
    return { id, items, name, titled: !items[0].symbiont && (!!name || items.some((item) => item.message || item.drive)) }
  }),
)

// What a question shows is looked at in its session.
const showOf = (id, key) =>
  waiting.show(
    waiting.all.value.find((item) => item.key === id),
    key,
  )
provideQuestionHost({ open: showOf, openPearl: null })
</script>
