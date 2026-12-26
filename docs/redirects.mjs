/**
 * The addresses of the site that lead elsewhere.
 *
 * apt and dnf ask below `/apt/` and `/rpm/`; the rules are those of
 * `packaging/linux/repository/redirects.txt`, in its order: the first match counts.
 */

import { existsSync, readFileSync, writeFileSync } from "node:fs"
import path from "node:path"

const lines = readFileSync(
  new URL("../packaging/linux/repository/redirects.txt", import.meta.url),
  "utf8",
)
  .trim()
  .split(/\r?\n/)

/** `[from, to, status]` of each, as the setting `redirects` of kohaku-docs 0.4 takes them. */
export const redirects = lines.map((line) => {
  const [from, to, status] = line.split(" ")
  return [from, to, Number(status)]
})

/** The folder that `kohaku-docs build` with these arguments writes; null for another command. */
function builtFolder([command, ...rest]) {
  if (command !== "build") return null
  const value = (...names) => rest[rest.findIndex((arg) => names.includes(arg)) + 1]
  const given = (...names) => rest.some((arg) => names.includes(arg))
  const cwd = given("--cwd") ? value("--cwd") : "."
  if (given("-o", "--out-dir")) return path.resolve(cwd, value("-o", "--out-dir"))
  return rest[0] && !rest[0].startsWith("-") ? path.resolve(cwd, rest[0], "dist") : null
}

/** Puts the rules before those that kohaku-docs 0.3 writes, which know no setting for it. */
export function completeWhenBuilt() {
  const folder = builtFolder(process.argv.slice(2))
  if (!folder) return
  process.once("exit", (code) => {
    const file = path.join(folder, "_redirects")
    if (code !== 0 || !existsSync(file)) return
    const written = readFileSync(file, "utf8")
    if (lines.every((line) => written.includes(line))) return
    writeFileSync(file, `${lines.join("\n")}\n${written}`)
  })
}
