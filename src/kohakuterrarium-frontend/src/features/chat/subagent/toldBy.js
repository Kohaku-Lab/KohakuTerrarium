/** Who gave a sub-agent its task: the creature of the conversation, or the sub-agent it was begun by. */

import { inject, provide } from "vue"

const TOLD_BY = "ktToldBy"

/** What is begun below this component was given its task by the sub-agent `name()`. */
export const provideToldBy = (name) => provide(TOLD_BY, name)

/** A getter for the sub-agent that gave the tasks here, "" where it was the creature. */
export const useToldBy = () => inject(TOLD_BY, () => "")
