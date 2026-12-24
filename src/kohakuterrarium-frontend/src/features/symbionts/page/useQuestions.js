/** The questions on the page of a Symbiont: their messages, and the one that is open as a whole. */

import { computed, ref, watch } from "vue"

import { isOpenQuestion } from "@/features/chat/widgets/widgetModel"
import { versionsOf } from "@/features/questions/model"
import { provideQuestionHost } from "@/features/questions/questionHost"
import { wantedQuestions } from "@/features/questions/wanted"
import { withQuestions } from "@/features/symbionts/model/questions"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"

export function useQuestions(id, { symbiont, entries: loaded, look }) {
  const store = useSymbiontsStore()
  const listed = computed(() => withQuestions(loaded.value, symbiont.value?.questions))
  const entries = computed(() => listed.value.entries)
  const messages = computed(() => listed.value.messages)
  const chosen = ref(null)

  /** Show all of the version `question`; opened while it is open, the view goes on to later ones. */
  function open(question, show = "") {
    const message = messages.value[question]
    chosen.value = { id: question, show, goesAlong: !message || isOpenQuestion(message) }
  }
  provideQuestionHost({ open, openPearl: null })

  const whole = computed(() => {
    const message = messages.value[chosen.value?.id]
    if (!message) return null
    const versions = versionsOf(Object.values(messages.value), message.payload.question_id)
    const shown = chosen.value.goesAlong ? versions.at(-1) : message
    return { message: shown, versions, show: chosen.value.show }
  })

  // Chosen in the list of what waits.
  const key = `symbiont:${id}`
  watch(
    () => !!messages.value[wantedQuestions[key]?.id],
    (here) => {
      if (!here) return
      open(wantedQuestions[key].id, wantedQuestions[key].show)
      delete wantedQuestions[key]
    },
    { immediate: true },
  )

  async function answer(question, action, values) {
    await store.answer(id, question, action, values)
    await look()
  }

  return { entries, messages, whole, close: () => (chosen.value = null), answer }
}
