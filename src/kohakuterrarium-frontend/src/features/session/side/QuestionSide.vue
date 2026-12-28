<template>
  <QuestionView v-if="found" :key="payload.id" class="h-full" :message="found.message" :versions="found.versions" :show="payload.show || ''" :away="ctx.chat.machineAwayAt(found.tab)" :machine="ctx.chat.machineOfTab(found.tab)" :next="next?.payload.title || ''" @next="questions.open(next.eventId)" @answer="answer" @pearl="questions.openPearl" :scope="scope" @open-file="openFile" />
  <p v-else class="m-0 p-6 text-center kt-text-body text-warm-500">{{ t("question.notHere") }}</p>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { isOpenQuestion } from "@/state/message/widgetModel"
import QuestionView from "@/features/questions/QuestionView.vue"
import { useQuestionHost } from "@/state/waiting/questionHost"
import { fileScope } from "@/features/session/model/canvas/conversationFiles"
import { findQuestion, openQuestions } from "@/features/session/model/questions"
import { creaturePlace } from "@/features/files/reference/creaturePlace"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useI18n } from "@/platform/i18n/i18n"

/** All of the question version `payload.id`, beginning with the shown thing `payload.show`. */
const props = defineProps({ payload: { type: Object, required: true } })
const ctx = useSessionV2()
const questions = useQuestionHost()
const { t } = useI18n()
const named = computed(() => findQuestion(ctx.chat, props.payload.id))
// Opened while it was open, the view goes on to the versions that follow.
const goesAlong = ref(false)
watch(
  () => props.payload.id,
  () => (goesAlong.value = !named.value || isOpenQuestion(named.value.message)),
  { immediate: true },
)
const found = computed(() => named.value && { ...named.value, ...(goesAlong.value && { message: named.value.versions.at(-1) }) })

const next = computed(() => openQuestions(ctx.chat).find((one) => one.eventId !== found.value?.message.eventId))

const scope = computed(() => found.value && { ...fileScope(ctx, found.value.tab), pwd: creaturePlace(ctx, found.value.tab).pwd })

/** Show a file that a page of the question leads to, with the way back to the question. */
function openFile({ path, hash, elsewhere, folder: { folder }, show }) {
  const back = { kind: "question", payload: { ...props.payload, id: found.value.message.eventId, show } }
  const file = elsewhere ? { path } : { path: folder + path, folder }
  const { session, creature } = scope.value
  ctx.openSide("file", { ...file, hash, scope: { session, creature }, back })
}

function answer(action, values) {
  if (!ctx.chat.submitUIReply(found.value.tab, found.value.message.eventId, action, values)) return ElMessage.error(t("touch.ask.notSent"))
  // On a phone the page covers the conversation, where the creature goes on.
  if (ctx.phone.value) ctx.closeSide()
}
</script>
