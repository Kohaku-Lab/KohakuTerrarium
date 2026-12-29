import { computed, inject } from "vue"

import { answerRows } from "@/features/chat/message/answers"
import { GO_TO_ANSWERED } from "@/features/chat/message/messageActions"
import { chosenIn, quoteOfRow } from "@/features/chat/room/answering/answered"
import { useRoom } from "@/features/chat/room/room"
import { messageId } from "@/features/chat/room/rows"
import { splitAnswered } from "@/state/message/answered"

/**
 * One message in the chat with a creature: what it answers, and answering it. `message` and `tab`
 * are refs, `place` gives where it stands in its conversation, `words` what is shown of it when
 * that is not its text.
 */
export function useAnswering({ message, tab, chat, place, words }) {
  const room = useRoom()
  const goTo = inject(GO_TO_ANSWERED, null)
  const split = computed(() => splitAnswered(message.value.contentParts))
  const quote = computed(() => (message.value.role === "user" ? split.value.quote : null))
  /** The message without what it answers. */
  const own = computed(() =>
    quote.value ? { ...message.value, contentParts: split.value.rest } : message.value,
  )
  const canAnswer = computed(() => Boolean(room) && !tab.value?.startsWith("ch:"))

  function answer() {
    const rows = chat.messagesByTab?.[tab.value] || []
    const index = place()
    if (!rows[index]) return
    const drawn = message.value.role === "user" ? [rows[index]] : answerRows(rows, index)
    room.replyTo(quoteOfRow(rows, index, { words: words(), chosen: chosenIn(drawn) }))
  }

  /** Whether the reader was just led here. */
  const flashing = computed(() => Boolean(room) && room.flash.value === messageId(message.value))

  return {
    flashing,
    quote,
    own,
    canAnswer,
    answer,
    /** Goes to the message that this one answers; null where nothing can. */
    goToAnswered: goTo && (() => goTo(quote.value, message.value)),
  }
}
