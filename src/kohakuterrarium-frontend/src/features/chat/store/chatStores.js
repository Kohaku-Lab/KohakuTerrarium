/**
 * The chat stores for the parts of the page that are there before any conversation is
 * opened: the store itself is large and loads with the first one. `chat.js` gives itself here.
 */

import { shallowRef } from "vue"

const use = shallowRef(null)

export const giveChatStores = (useChatStore) => void (use.value = useChatStore)

/** The chat store of `scope`, or null while no conversation has been loaded in this page. */
export const chatStoreOf = (scope) => use.value?.(scope) ?? null

/** `useChatStore`, loaded where it is not there yet. */
export async function loadChatStores() {
  return (use.value ??= (await import("@/features/chat/store/chat")).useChatStore)
}
