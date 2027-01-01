<template>
  <div ref="listEl">
    <section v-for="{ sessionId, chat } in items ? [] : waiting.unsent.value" :key="sessionId" class="px-4 pb-3 flex flex-col gap-1.5" data-test="waiting-unsent">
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
        <CutOffRow v-else-if="item.cutOff" :item="item" @open="waiting.show(item)" />
        <div v-else class="kt-row flex items-stretch">
          <WaitingRow class="flex-1 min-w-0" :item="item" :now="since[questionId(item)]" :beside="!!questionId(item)" :narrow="narrow" @click="open?.(item) || waiting.show(item)" />
          <button v-if="questionId(item)" type="button" class="kt-v2-line shrink-0 min-w-11 pr-4 border-x-0 border-t-0 border-b bg-transparent kt-text-body text-warm-600 dark:text-warm-300 hover:text-warm-800 dark:hover:text-warm-100 active:bg-warm-200/60 dark:active:bg-warm-800" :class="[narrow ? 'pl-0' : 'pl-3', ready ? '' : 'opacity-60']" :aria-disabled="!ready" :title="t('question.no')" :data-test="`waiting-decline-${item.key}`" @click="guard(() => waiting.decline(item))">{{ t("question.notNeeded") }}</button>
        </div>
      </template>
    </section>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import AnswersOut from "@/features/questions/AnswersOut.vue"
import { provideQuestionHost } from "@/state/waiting/questionHost"
import { isAsked } from "@/features/questions/model"
import { whenLabel } from "@/state/sessions/saved/historyRows"
import { UIEventBlock } from "@/features/chat/message/lazyBlock"
import CutOffRow from "@/features/waiting/CutOffRow.vue"
import PromptCard from "@/features/waiting/PromptCard.vue"
import PromptTitle from "@/features/waiting/PromptTitle.vue"
import SinceAsked from "@/features/waiting/SinceAsked.vue"
import WaitingRow from "@/features/waiting/WaitingRow.vue"
import { askedAt, bySession } from "@/features/waiting/model"
import { shownWho } from "@/state/waiting/shownWho"
import { questionId, useSinceAsked } from "@/features/waiting/sinceAsked"
import { useSettledTap } from "@/state/waiting/useSettledTap"
import { useWaiting } from "@/features/waiting/useWaiting"
import { useI18n } from "@/platform/i18n/i18n"
import { lazyView } from "@/platform/pageVersion/lazyView"

/**
 * Everything that is open for the user, by session, those someone stands still for first.
 * What this window follows is answered here (`answer(item, id, values)`; `read(item)` for a
 * whole call), the rest leads to its session or is declined from here. What a restart cut
 * off goes on from here, all creatures of its session at once. A proposal says
 * when its work is in already or gone. Answers that are not sent yet stand first; not with
 * `items`, which are the only ones to show then. `narrow` is for a column beside something. `open(item)`
 * may show an item in another place than its session, and says whether it did.
 */
const props = defineProps({ items: { type: Array, default: null }, narrow: { type: Boolean, default: false }, open: { type: Function, default: null } })
defineEmits(["answer", "read"])

const StoppedDrive = lazyView(() => import("@/features/drives/StoppedDrive.vue"))

const { t } = useI18n()
const waiting = useWaiting()
const shown = computed(() => props.items || waiting.all.value)
const since = useSinceAsked(shown)
const listEl = ref(null)
// A row that comes or goes moves the others in the list.
const { ready, guard } = useSettledTap(listEl, () => shown.value.map(({ key }) => key).join())
// A row leads there by itself; it needs the line only when that says more.
const groups = computed(() =>
  bySession(shown.value).map(({ id, items }) => {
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
