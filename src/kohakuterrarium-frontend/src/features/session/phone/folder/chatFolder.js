/** What the folder of a phone's chat knows of a creature's model. */

import { variationGroups } from "@/features/session/model/phone/modelPick"

export { modelOfCreature } from "@/features/session/model/phone/phoneModel"

/** The names of the options of a model that have a field: those it offers, or while its entry is not known those chosen. */
export function variationsShown(entry, selections) {
  const names = entry
    ? variationGroups(entry)
        .filter((group) => group.options.length > 1)
        .map((group) => group.name)
    : Object.keys(selections || {})
  return names.filter((group) => group !== "context")
}
