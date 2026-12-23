/**
 * Vite plugin that names the parts of Element Plus a file uses.
 *
 * `import { ElTable } from "element-plus"` reaches the whole library, so the
 * build cannot tell which view needs the table. Every such import becomes one of
 * the component's own folder, and brings the component's styles along. The dev
 * server keeps the library in one piece and only gets the styles.
 */

import { existsSync, readdirSync, readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"

const LIBRARY = fileURLToPath(new URL("../node_modules/element-plus/es/", import.meta.url))
const WHOLE = new Set(["element-plus", "element-plus/es"])

const kebab = (name) => name.replace(/\B([A-Z])/g, "-$1").toLowerCase()

/** Exported name → folder below `library`, for its components and hooks. */
export function partFolders(library = LIBRARY) {
  const folders = {}
  for (const kind of ["components", "hooks"])
    for (const name of readdirSync(`${library}/${kind}`)) {
      const index = `${library}/${kind}/${name}/index.mjs`
      if (!existsSync(index)) continue
      const exported = /export \{([^}]*)\}/.exec(readFileSync(index, "utf8"))?.[1] || ""
      for (const part of exported.split(",")) {
        const as = part
          .trim()
          .split(/\s+as\s+/)
          .at(-1)
        if (as && as !== "default") folders[as] ??= `${kind}/${name}`
      }
    }
  return folders
}

const hasStyle = (name) => existsSync(`${LIBRARY}components/${name}/style/css.mjs`)

/** Imports of the styles the components `names` bring along. */
export function styleImports(names) {
  return names
    .map((name) => kebab(name.replace(/^El/, "")))
    .filter(hasStyle)
    .map((name) => `import "element-plus/es/components/${name}/style/css";`)
    .join("")
}

/** `code` with each import of the whole library as imports of its parts. */
export function withParts(code, ast, folders) {
  let out = code
  for (const node of ast.body.toReversed()) {
    if (node.type !== "ImportDeclaration" || !WHOLE.has(node.source.value)) continue
    const names = node.specifiers.map((part) => part.imported?.name)
    const unknown = names.filter((name) => !folders[name])
    if (unknown.length) throw new Error(`Element Plus has no part ${unknown.join(", ")}`)
    const parts = node.specifiers.map(
      ({ local }, i) =>
        `import { ${names[i]} as ${local.name} } from "element-plus/es/${folders[names[i]]}/index.mjs";`,
    )
    out = out.slice(0, node.start) + parts.join("") + styleImports(names) + out.slice(node.end)
  }
  return out
}

export function elementParts() {
  let folders = null
  return {
    name: "kt-element-parts",
    enforce: "post",
    apply: () => !process.env.VITEST,
    configResolved({ command }) {
      if (command === "build") folders = partFolders()
    },
    transform(code, id) {
      if (id.includes("node_modules") || !/from\s*["']element-plus(\/es)?["']/.test(code))
        return null
      if (folders) return { code: withParts(code, this.parse(code), folders), map: null }
      const names = [...code.matchAll(/\bimport\s*\{([^}]*)\}\s*from\s*["']element-plus["']/g)]
        .flatMap((match) => match[1].split(","))
        .map((part) => part.trim().split(/\s+as\s+/)[0])
      return { code: `${styleImports(names)}${code}`, map: null }
    },
  }
}
