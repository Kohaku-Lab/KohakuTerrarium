/**
 * Vite plugin that names the parts of Element Plus a file uses.
 *
 * `import { ElTable } from "element-plus"` reaches the whole library, so the
 * build cannot tell which view needs the table. Every such import becomes one of
 * the component's own folder, and brings the component's styles along. The dev
 * server keeps the library in one piece and only gets the styles.
 *
 * A dialog, a drawer or a question also brings the module that lets Back close it.
 */

import { existsSync, readdirSync, readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"

const LIBRARY = fileURLToPath(new URL("../node_modules/element-plus/es/", import.meta.url))
const WHOLE = new Set(["element-plus", "element-plus/es"])
/** What lets Back close which parts, by its path under `src`. */
const CLOSED_BY_BACK = {
  "platform/navigation/dialogBack": ["ElDialog", "ElDrawer"],
  "platform/navigation/questionBack": ["ElMessageBox"],
}

const posix = (id) => id.replaceAll("\\", "/")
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

/** The imports that let Back close the dialogs, drawers and questions among `names`, for the file `id`. */
export function backImport(names, id = "") {
  return Object.entries(CLOSED_BY_BACK)
    .filter(([path, parts]) => {
      const used = names.some((name) => parts.includes(name))
      return used && !posix(id).endsWith(`/src/${path}.js`)
    })
    .map(([path]) => `import "@/${path}";`)
    .join("")
}

/** The names a file imports from the library, whatever it calls them. */
function importedNames(code, source) {
  return [...code.matchAll(/\bimport\s*\{([^}]*)\}\s*from\s*["']([^"']+)["']/g)]
    .filter((match) => source(match[2]))
    .flatMap((match) => match[1].split(","))
    .map((part) => part.trim().split(/\s+as\s+/)[0])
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
      const back = backImport(
        importedNames(code, (source) => WHOLE.has(source)),
        id,
      )
      if (folders) return { code: back + withParts(code, this.parse(code), folders), map: null }
      const names = importedNames(code, (source) => source === "element-plus")
      return { code: `${back}${styleImports(names)}${code}`, map: null }
    },
  }
}
