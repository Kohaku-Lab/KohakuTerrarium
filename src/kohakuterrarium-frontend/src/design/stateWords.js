/** The words of what `CreatureMark` draws for `state`; `t` gives the texts of the app. */
export function stateWords(state, t) {
  switch (state) {
    case "waiting":
      return t("touch.ask.waits")
    case "asked":
      return t("question.list")
    case "outage":
      return t("outage.state")
    case "away":
      return t("machine.awayShort")
    default:
      return t(`common.status.${state === "running" ? "processing" : state}`)
  }
}

/**
 * What a screen reader calls the row of a conversation: its name first, then what it is, how it
 * stands and what is new. `row`: `{ name, kind, privileged, beside }`, `beside` words after the name.
 */
export function rowWords(row, { state, unread, t }) {
  const name = row.kind === "channel" ? t("said.channel", { name: row.name }) : row.name
  const rank = row.privileged && t("graph.node.privileged")
  const stands = row.kind !== "channel" && state && stateWords(state, t)
  return [name, row.beside, rank, stands, unread && t("said.unread", { n: unread })]
    .filter(Boolean)
    .join(", ")
}
