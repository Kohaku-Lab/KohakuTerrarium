/** Whether the address this page came from was closed, and opens again only at the computer. */

import { ref } from "vue"

/** The close code of a socket whose address somebody has to open again. */
const ADDRESS_CLOSED = 4410

export const addressClosed = ref(false)

/** Listen to a socket of the page's own server; one that opens later proves the address is back. */
export function heedAddress(socket) {
  socket.addEventListener?.("open", () => (addressClosed.value = false))
  socket.addEventListener?.("close", ({ code }) => {
    if (code === ADDRESS_CLOSED) addressClosed.value = true
  })
  return socket
}
