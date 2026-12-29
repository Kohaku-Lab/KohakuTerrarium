/** Sessions that have a page of their own, such as that of a Gems, which opens in place of their tab. */

let find = () => null

/** `look(target, conversation)` gives the tab for a session, or null; `conversation` is "" for any of it. */
export function giveSessionHomes(look) {
  find = look
}

export const homeOfSession = (target, conversation = "") => find(target, conversation)
