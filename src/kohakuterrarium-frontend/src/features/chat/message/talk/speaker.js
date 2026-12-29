/**
 * Who answers in a conversation, where the page around it has two that look alike.
 *
 * The page gives a ref of `{name, look, icon, writeTo, toldAs, answeredAs}`: the name and the face (an id
 * of a look; `icon` where there is none) that stand above each answer, what the message box
 * says while it is empty, the step of a guide that a message sent here ends, and the one that
 * ends once it is answered. Without one a conversation looks as everywhere else.
 */

import { inject, provide } from "vue"

const SPEAKER = "ktSpeaker"

export const provideSpeaker = (speaker) => provide(SPEAKER, speaker)

export const useSpeaker = () => inject(SPEAKER, null)
