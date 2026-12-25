// Host adapters for clipboard, UI replies, site adornment and Markdown origin.
// An optional saverFor(tab) gives `saveFile` for files too big for an edited message.
// An optional droppedReference({event} or {paths}) gives the label of a dropped file of the workspace.
// An optional getViewOwner identity supplements shared instance, tab and row guards.
import { inject, provide } from "vue"

export const MESSAGE_ACTIONS_KEY = "ktMessageActions"
// Where the chat around the messages provides droppedReference.
export const DROPPED_REFERENCE = "ktDroppedReference"
// Where the page around a chat provides {offered(), busy, from({turn, branch, agent})}: to go on
// from an answer in a new session.
export const CONTINUE_APART = "ktContinueApart"
// Where a running session provides {offered(agent), from({turn, branch, agent, answer})}: the
// creature becomes two, the second one knowing everything up to that answer.
export const BECOME_TWO = "ktBecomeTwo"

export function provideMessageActions(actions) {
  provide(MESSAGE_ACTIONS_KEY, actions)
}

export function useMessageActions() {
  return inject(MESSAGE_ACTIONS_KEY, null)
}
