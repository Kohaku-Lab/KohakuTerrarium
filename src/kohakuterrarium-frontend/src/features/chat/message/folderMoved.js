/** The words a session keeps of a change of its working folder, read for the page. */

const MOVED = [
  /^The working folder was changed from (?<from>.+) to (?<to>.+)$/,
  /^工作目录已从 (?<from>.+) 改为 (?<to>.+)$/,
  /; the working folder is now (?<to>.+)$/,
]
const UNKNOWN = ["(none)", "(未设置)"]

/** `{ from, to }` of such a text, `from` empty when nobody knows it; `null` for another one. */
export function folderMoved(text) {
  for (const pattern of MOVED) {
    const found = pattern.exec(text)?.groups
    if (found) return { from: UNKNOWN.includes(found.from) ? "" : found.from || "", to: found.to }
  }
  return null
}

/** What the page says of the message `one` of the system. */
export function systemText(one, t) {
  if (!one.moved) return one.content
  return t(one.moved.from ? "chat.row.folderMoved" : "chat.row.folderNow", one.moved)
}
