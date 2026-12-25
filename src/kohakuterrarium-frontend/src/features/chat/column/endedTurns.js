import { perMessage, placesIn } from "@/features/chat/transcript/places"
import { keptTurns } from "@/features/session/model/changes/changesOf"
import { endsTurn } from "@/features/session/touch/files/changes"

/** `(message)` gives the messages of the turn that ends with it, null when none does; `busy` says whether the last one still goes on. */
export function endedTurns(messages, busy = () => false) {
  const placeOf = placesIn(messages)
  const turnAt = keptTurns()
  return perMessage((message) => {
    const at = placeOf(message)
    return endsTurn(messages.value, at, busy()) ? turnAt(messages.value, at) : null
  })
}
