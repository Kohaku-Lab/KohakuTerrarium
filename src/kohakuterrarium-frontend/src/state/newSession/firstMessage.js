/**
 * The message a new session was started with. It is left here under the
 * session's id and sent through the composer of its chat as soon as that chat
 * is connected; a message that cannot be sent stays there as a draft, and so
 * does one left with `send: false`, which is selected, so that typing replaces it,
 * unless that would open an on-screen keyboard. What the user has begun to write in that chat stays in
 * the composer.
 */

import { nextTick, shallowReactive, watch } from "vue"

const waiting = shallowReactive(new Map())
const isTouch = () => Boolean(window.matchMedia?.("(pointer: coarse)").matches)

/** Leave `{ text, attachments }` for the chat of session `id`; `onTaken` runs once the chat has it, `spoken` says that the text was. */
export function leaveFirstMessage(
  id,
  { text, attachments = [], onTaken, send = true, spoken = false },
) {
  if (id && (text.trim() || attachments.length))
    waiting.set(id, { text, attachments, onTaken, send, spoken })
}

/** The id under which a message waits for `chat`'s session, or null. */
export const firstMessageOf = (chat) =>
  [chat._instanceId, chat._instanceGraphId].find((id) => waiting.has(id)) || null

/** Take what was left for `chat`'s session. */
export function useFirstMessage({ chat, tabKey, composer }) {
  watch(
    () =>
      chat._historyLoaded && chat.wsStatus === "open" && tabKey.value ? firstMessageOf(chat) : null,
    async (id) => {
      if (!id) return
      const { text, attachments, onTaken, send, spoken } = waiting.get(id)
      waiting.delete(id)
      const { inputText, attachments: files } = composer
      const begun = { text: inputText.value, files: files.value }
      inputText.value = text
      files.value = attachments
      onTaken?.()
      if (spoken) composer.noteSpoken?.()
      await nextTick()
      // The composer sends what it holds now; what was begun may follow at once.
      const sending = send && composer.send({ handed: true })
      if (begun.text.trim())
        inputText.value = [inputText.value, begun.text].filter(Boolean).join("\n\n")
      if (begun.files.length) files.value = [...files.value, ...begun.files]
      if (send) await sending
      else if (!isTouch()) {
        composer.composerEl?.value?.focus()
        if (!begun.text.trim()) composer.composerEl?.value?.textarea?.select()
      }
    },
    { immediate: true, flush: "post" },
  )
}
