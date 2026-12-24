/** What a place says while it is being set up, in the language of the page. */

const STAGES = [
  [/^step (\d+) of (\d+)$/, "step", ["now", "of"]],
  [/^downloading what reads the words, (\d+) of (\d+) MB$/, "words", ["now", "of"]],
  [/^downloading what drives the browser, (\d+) of (\d+) MB$/, "driver", ["now", "of"]],
  [/^downloading (.+), (\d+) of (\d+) MB$/, "download", ["name", "now", "of"]],
  [/^unpacking (.+)$/, "unpack", ["name"]],
  [/^starting Android for the first time$/, "android", []],
  [/^getting Debian$/, "debian", []],
  [/^installing WSL$/, "wsl", []],
  [/^installing programs$/, "programs", []],
]

/** The stage in words; one this page does not know stays as the machine said it. */
export function stageText(stage, t) {
  for (const [pattern, key, names] of STAGES) {
    const found = pattern.exec(stage || "")
    if (!found) continue
    const values = Object.fromEntries(names.map((name, index) => [name, found[index + 1]]))
    return t(`computer.stage.${key}`, values)
  }
  return stage || ""
}
