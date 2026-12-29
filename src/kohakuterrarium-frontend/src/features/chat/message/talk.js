/**
 * A conversation with one creature that reads like talking to somebody: the page around it
 * folds the calls of an answer into one line of words, and nobody's own messages say "You".
 *
 * The page gives `{ writeTo(), folds(message), doing(messages), Steps }`: what the message box
 * says while it is empty, whether the calls of a message are folded, what the creature does
 * now in a few words, and the component of the line (`calls`, `open`, emits `toggle`).
 * Without it a conversation looks as everywhere else.
 */

import { inject, provide } from "vue"

const TALK = "ktTalk"

export const provideTalk = (talk) => provide(TALK, talk)

export const useTalk = () => inject(TALK, null)
