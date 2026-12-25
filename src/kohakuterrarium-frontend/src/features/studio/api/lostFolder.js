/** A server that has started again has no folder open; it gets back the one that is open here. */

let open = async () => false
let opening = null

/** `giveBack` opens the folder on the server again, and answers whether it did. */
export function onNoWorkspace(giveBack) {
  open = giveBack
}

/** Have it opened, once for all that ask meanwhile; whether it is open now. */
export function openAgain() {
  opening ??= open()
    .catch(() => false)
    .finally(() => (opening = null))
  return opening
}
