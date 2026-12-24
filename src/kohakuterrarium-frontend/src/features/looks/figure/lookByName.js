import { inject, provide } from "vue"

const KEY = Symbol("ktLookByName")

/** Say how the creatures of the conversations below look: `lookOf(name)` is the id of a look, or "". */
export const provideLookByName = (lookOf) => provide(KEY, lookOf)

/** The look of a creature by its name; "" for all where nobody said. */
export const useLookByName = () => inject(KEY, () => "")
