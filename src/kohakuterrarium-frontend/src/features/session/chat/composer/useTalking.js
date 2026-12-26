import { watch } from "vue"

import { useConversation } from "@/features/voice/conversation/useConversation"

/** Resolves once `is()` is no more. */
const without = (is) =>
  new Promise((resolve) => {
    const stop = watch(is, (now) => !now && (resolve(), queueMicrotask(() => stop())), {
      immediate: true,
    })
  })

/** Talking in the conversation of a message box: `props` has its `composer`, `chat` and `tabKey`. */
export function useTalking(props) {
  const { composer } = props
  return useConversation({
    place: composer.draftKey,
    at: () => ({ chat: props.chat.$id, tab: props.tabKey }),
    names: composer.spokenOf,
    write: composer.writeSpoken,
    send: async () => {
      // The message before may still be on its way out.
      await without(() => composer.sending.value)
      await composer.send()
    },
  })
}
