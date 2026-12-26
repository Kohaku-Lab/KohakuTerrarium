import { nameList } from "@/platform/i18n/nameList"

const NAMES_SHOWN = 3

/** Every creature that `item` is about: of what a restart cut off there may be several. */
export const creaturesOf = (item) => item.cutOff?.creatures || [item.who]

const howOf = ({ crashed, unexpected }) => (crashed ? "crashed" : unexpected ? "ended" : "cutOff")

/** The text for what cut off `item`, a restart of KT, its end without a word or that of the creatures' process only: its `form`. */
export const cutOffKey = ({ cutOff }, form) => `node.${howOf(cutOff)}.${form}`

/** The name to show for who asks: of a session of Studio the creature it is about. */
export function shownWho(item) {
  const names = item.cutOff?.names
  return names ? nameList(names, NAMES_SHOWN) : item.called || item.who
}
