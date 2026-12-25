/** The words a session keeps of a change of its working folder, read for the page. */

const MOVED = [
  /^The working folder was changed from (?<from>.+) to (?<to>.+)$/,
  /^工作目录已从 (?<from>.+) 改为 (?<to>.+)$/,
  /; the working folder is now (?<to>.+)$/,
  /^The messages before this one were made on the machine (?<quote>['"])(?<machine>.+)\k<quote>, in (?<from>.+)\. Files changed there are not in the folder used now: (?<to>.+)\.$/,
]
const UNKNOWN = ["(none)", "(未设置)"]

/** `{ from, to }` of such a text, `from` empty when nobody knows it, and the `machine` that
 * worked in `from` when another one goes on in `to`; `null` for another text. */
export function folderMoved(text) {
  for (const pattern of MOVED) {
    const found = pattern.exec(text)?.groups
    if (!found) continue
    const from = UNKNOWN.includes(found.from) ? "" : found.from || ""
    return { from, to: found.to, ...(found.machine ? { machine: found.machine } : {}) }
  }
  return null
}

/** What the page says of the message `one` of the system. */
export function systemText(one, t) {
  if (!one.moved) return one.content
  if (one.moved.machine) return t("chat.row.folderThere", one.moved)
  return t(one.moved.from ? "chat.row.folderMoved" : "chat.row.folderNow", one.moved)
}
