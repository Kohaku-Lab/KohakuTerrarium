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
          <UIEventBlock :message="item.message" @reply="({ actionId, values }) => $emit('answer', item, actionId, values)" />
        </div>
        <PromptCard v-else-if="item.message" class="mx-3 mb-3" :item="item" @read="$emit('read', item)" @answer="(id, values) => $emit('answer', item, id, values)" />
        <StoppedDrive v-else-if="item.drive && item.row.is_live" class="mx-3 mb-3" :session-id="item.sessionId" :drive="item.drive" @decided="waiting.decided">
          <PromptTitle class="flex-1" :item="item" /><span class="shrink-0" data-test="waiting-since">{{ whenLabel(askedAt(item), t) }}</span>
        </StoppedDrive>
        <WaitingRow v-else :item="item" @click="waiting.show(item)" />
      </template>
    </section>
  </div>
</template>

<script setup>
import { computed } from "vue"

import StoppedDrive from "@/features/drives/StoppedDrive.vue"
import AnswersOut from "@/features/questions/AnswersOut.vue"
import { provideQuestionHost } from "@/features/questions/questionHost"
import { isAsked } from "@/features/questions/model"
import { whenLabel } from "@/features/history/list/historyRows"
import { UIEventBlock } from "@/features/chat/message/lazyBlock"
import PromptCard from "@/features/shell/waiting/PromptCard.vue"
import PromptTitle from "@/features/shell/waiting/PromptTitle.vue"
import WaitingRow from "@/features/shell/waiting/WaitingRow.vue"
import { askedAt, bySession } from "@/features/shell/waiting/model"
import { useWaiting } from "@/features/shell/waiting/useWaiting"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Everything that is open for the user, by session, those someone stands still for first.
 * What this window follows is answered here (`answer(item, id, values)`; `read(item)` for a
 * whole call), the rest leads to its session. Answers that are not sent yet stand first.
 */
defineEmits(["answer", "read"])

const { t } = useI18n()
const waiting = useWaiting()
// A row leads there by itself; it needs the line only when that says more.
const groups = computed(() =>
  bySession(waiting.all.value).map(({ id, items }) => {
    const said = waiting.sessionName(id)
    const name = items.every((item) => item.who === said) ? "" : said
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
