/** What the user answered to a question of any kind, in words. */

import { confirmWords } from "@/features/shell/waiting/approval"
import { endOf } from "@/features/questions/model"

/** What an answer that was not told to its creature yet waits for: its `machine`, or the server. */
export const answerAwaits = (machine, t) =>
  machine ? t("interaction.waitsFor", { machine }) : t("chat.awaitsLink")

/** The first thing typed or chosen in the fields of a form; "" for none. */
function firstField(values) {
  const given = Object.values(values || {})
    .flat()
    .filter((value) => ["string", "number"].includes(typeof value))
  return given.map((value) => String(value).trim()).find(Boolean) || ""
}

/** The label of the chosen button, the chosen options, the text or the first field; else "your answer". */
export function answerGiven(spec, resolution, t) {
  const { repliedActionId, repliedValues } = resolution
  const button = (confirmWords(spec, t).options || []).find(({ id }) => id === repliedActionId)
  return (
    button?.label ||
    endOf(spec, resolution, t) ||
    firstField(repliedValues) ||
    t("question.yourAnswer")
  )
}
