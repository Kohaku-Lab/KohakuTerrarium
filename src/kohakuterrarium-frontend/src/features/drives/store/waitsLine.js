/** What a drive waits for that its creature gave away, in one line. */

import { listText } from "@/platform/i18n/listText"

// With more than this, the first two are named and the rest counted.
const NAMED = 3

/** `waits` is what the server tells, `{kind, name}` each; `t` gives the words of drives. */
export function waitsLine(t, waits) {
  const commands = waits.filter(({ kind }) => kind === "command").length
  const names = [...new Set(waits.map(({ kind, name }) => t(`waits.${kind}`, { name, commands })))]
  const shown =
    names.length > NAMED ? [...names.slice(0, 2), t("waits.more", { n: names.length - 2 })] : names
  return t("waits.line", { what: listText(shown) })
}
