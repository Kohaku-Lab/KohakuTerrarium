/**
 * Messages whose sending ended without an answer: the server may have them. What is
 * sent again from the same place within a while keeps its id, so that it arrives once.
 */

const KEPT_MS = 10 * 60_000

// By place, the last one: `{said, id, until}`.
const unsure = new Map()

const refused = (error) => {
  const status = error?.response?.status
  return status >= 400 && status < 500 && status !== 408
}

/** Where a message is said: conversation `tab` of `session`, with the creature `owner`. */
export const placeOf = (session, tab, owner = "") => JSON.stringify([session, tab, owner])

/**
 * The place of conversation `tab` of the chat store `chat`. What is said there `beside`
 * the draft has one of its own.
 */
export const placeIn = (chat, tab, beside = false) => {
  const owner = chat.creatureIdsByTab?.[tab] || ""
  const session = chat._instanceGraphId || chat._instanceId
  return placeOf(session, tab, beside ? `${owner}/beside` : owner)
}

/** An id for a message of a channel. */
export const channelMessageId = () =>
  `msg_${Array.from(crypto.getRandomValues(new Uint8Array(6)), (byte) => byte.toString(16).padStart(2, "0")).join("")}`

/** The id of the message `said` at `place`; `mint` makes the one of a new message. */
export function idFor(place, said, mint) {
  const one = unsure.get(place)
  const again = one && one.until > Date.now() && one.said === JSON.stringify(said)
  return again ? one.id : mint()
}

/** Send the message `said` under `id` through `send`, and remember it when no answer comes. */
export async function sendUnder(id, place, said, send) {
  // Another message may have become unsure meanwhile.
  const settle = () => unsure.get(place)?.id === id && unsure.delete(place)
  try {
    const answer = await send()
    settle()
    return answer
  } catch (error) {
    if (refused(error)) settle()
    else unsure.set(place, { said: JSON.stringify(said), id, until: Date.now() + KEPT_MS })
    throw error
  }
}

/** What is said at `place` from now on is new: its draft was emptied. */
export const forgetUnsure = (place) => unsure.delete(place)
