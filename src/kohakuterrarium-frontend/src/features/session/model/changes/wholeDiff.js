/** Both whole texts of a file that differs from the last commit. */

import { bothTexts, textBefore } from "@/design/diff/diffLines"
import { filesAt } from "@/features/files/filesAt"
import { fullPath } from "@/features/files/paths"
import { terrariumAPI } from "@/platform/api/api"

const WHOLE = 100_000
const isCut = ({ truncated, hunks }) =>
  truncated || (hunks || []).some((hunk) => hunk.lines.some((line) => line.cut))

/**
 * The server's answer for `row`, one of the files in `list`, with `texts` (`{old, new}`),
 * which is null when there are no lines. `truncated` says that the texts end too early.
 */
export async function wholeDiff({ session, creature, node, list, row }) {
  const ask = (context) =>
    terrariumAPI.getDiff(session, creature, {
      path: row.path,
      oldPath: row.old_path,
      root: list.root,
      context,
    })
  const answer = await ask(WHOLE)
  if (!answer.hunks?.length) return { ...answer, texts: null }
  if (!isCut(answer)) return { ...answer, texts: bothTexts(answer.hunks) }
  const texts = row.status === "deleted" ? null : await fromFile({ ask, node, list, row })
  return { ...answer, truncated: !texts, texts: texts || bothTexts(answer.hunks) }
}

/** The texts of a long file: it is read, and what it was before follows from its changed lines. */
async function fromFile({ ask, node, list, row }) {
  try {
    const { content } = await filesAt(node).readFile(fullPath(list.root, row.path))
    if (row.status === "added") return { old: "", new: content }
    const changed = await ask(0)
    const old = isCut(changed) ? null : textBefore(content, changed.hunks)
    return old == null ? null : { old, new: content }
  } catch {
    return null
  }
}
