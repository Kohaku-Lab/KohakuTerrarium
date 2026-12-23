/**
 * Vite plugin that gives a page the texts of one language at a time.
 *
 * A topic file holds one subject in every language:
 *
 *   export default { en: { "topic.key": "…" }, ja: { … }, … }
 *
 * Every file, or folder with an index.js, of a directory in `TOPICS` is a
 * topic: being there registers it. `<file>?texts=<language>` is the part of
 * one language, and these modules put the parts together:
 *
 *   virtual:kt-texts/app/<language>      the main dictionary and the topics of the app
 *   virtual:kt-texts/session/<language>  the topics of the session shell
 *   virtual:kt-texts/settings/<language> the topics that only Settings shows
 *   virtual:kt-texts/gems/<language>     the topics that only Gems show
 *   virtual:kt-texts/accounts/<language> the topics that only the pages about accounts show
 *   virtual:kt-texts/studio/<language>   the topics that only the Studio app shows
 *   virtual:kt-texts/deletion/<language> the topics that only the question before a deletion shows
 *   virtual:kt-texts/loaders             language → loader of all of them and Element Plus's own texts, without English
 *   virtual:kt-texts/app-all             language → texts of the app, for a host with one file
 *
 * With `{ split: true }` every language but English is a chunk of its own, and
 * the build fails when anything else brings another language along.
 */

import { existsSync, readdirSync } from "node:fs"
import { fileURLToPath } from "node:url"

import { LANGUAGES } from "../src/platform/i18n/languages.js"

const posix = (id) => id.replaceAll("\\", "/")
const source = (path) => posix(fileURLToPath(new URL(`../src/${path}`, import.meta.url)))

const LOCALES = source("platform/i18n/locales")
const TOPICS = {
  app: LOCALES,
  session: source("features/session/model/strings"),
  settings: `${LOCALES}/settings`,
  gems: `${LOCALES}/gems`,
  accounts: `${LOCALES}/accounts`,
  studio: `${LOCALES}/studio`,
  deletion: `${LOCALES}/deletion`,
}
/** Topics whose English comes with their page; another language has them from its start. */
const LATER = ["settings", "gems", "accounts", "studio", "deletion"]

const PREFIX = "virtual:kt-texts/"
const PART = /\?(?:.*&)?texts=([\w-]+)/
const OTHERS = LANGUAGES.filter((language) => language !== "en")
const NOT_TOPICS = new Set(["index", "all", ...LANGUAGES].map((name) => `${name}.js`))

const elementFile = (language) => `element-plus/es/locale/lang/${language.toLowerCase()}.mjs`
const mainFile = (language) => `${LOCALES}/${language}.js`

/** The topic files of a directory. */
export function topicFiles(dir) {
  return readdirSync(dir, { withFileTypes: true })
    .filter((entry) =>
      entry.isDirectory()
        ? existsSync(`${dir}/${entry.name}/index.js`)
        : entry.name.endsWith(".js") &&
          !entry.name.endsWith(".test.js") &&
          !NOT_TOPICS.has(entry.name),
    )
    .map((entry) =>
      entry.isDirectory() ? `${dir}/${entry.name}/index.js` : `${dir}/${entry.name}`,
    )
    .sort()
}

/** A module that merges the default exports of `files`; a later file wins. */
function merged(files) {
  const imports = files.map((file, i) => `import t${i} from ${JSON.stringify(file)}`)
  return `${imports.join("\n")}\nexport default { ${files.map((_, i) => `...t${i}`).join(", ")} }`
}

function virtualModule(name) {
  const [group, language] = name.split("/")
  if (language && TOPICS[group] && LANGUAGES.includes(language)) {
    const topics = topicFiles(TOPICS[group]).map((file) => `${file}?texts=${language}`)
    return merged(group === "app" ? [mainFile(language), ...topics] : topics)
  }
  if (name === "loaders") {
    const later = LATER.map((_, i) => `...later[${i}].default`).join(", ")
    const load = (language) => {
      const parts = [
        `${PREFIX}session/${language}`,
        elementFile(language),
        `${PREFIX}app/${language}`,
      ]
      const files = [...parts, ...LATER.map((group) => `${PREFIX}${group}/${language}`)]
      return (
        `Promise.all([${files.map((file) => `import("${file}")`).join(", ")}])` +
        `.then(([session, element, app, ...later]) => ({ app: { ...app.default, ${later} }, session: session.default, element: element.default }))`
      )
    }
    const rows = OTHERS.map((language) => `${JSON.stringify(language)}: () => ${load(language)}`)
    return `export default {\n${rows.join(",\n")}\n}`
  }
  if (name === "app-all") {
    const imports = OTHERS.map((language, i) => `import t${i} from "${PREFIX}app/${language}"`)
    const rows = OTHERS.map((language, i) => `${JSON.stringify(language)}: t${i}`)
    return `${imports.join("\n")}\nexport default { ${rows.join(", ")} }`
  }
  return null
}

const cut = (text, node) => text.slice(0, node.start) + text.slice(node.end)
const names = (text, name) =>
  new RegExp(`(?<![\\w$])${name.replaceAll("$", "\\$")}(?![\\w$])`).test(text)

/** The part of `language` of a topic file's source; null when the file is not a topic. */
export function textsOf(code, ast, language) {
  const table = ast.body.find((node) => node.type === "ExportDefaultDeclaration")?.declaration
  if (table?.type !== "ObjectExpression") return null
  const parts = {}
  for (const property of table.properties) {
    const name = property.key?.name ?? property.key?.value
    if (property.computed || !LANGUAGES.includes(name)) return null
    parts[name] = property.value
  }
  const part = parts[language]
  const texts = part ? code.slice(part.start, part.end) : "{}"
  let rest = `${code.slice(0, table.start)}(${texts})${code.slice(table.end)}`
  const imports = ast.body.filter((node) => node.type === "ImportDeclaration")
  const used = imports.reduceRight((text, node) => cut(text, node), rest)
  for (const node of imports.toReversed())
    if (node.specifiers.length && !node.specifiers.some(({ local }) => names(used, local.name)))
      rest = cut(rest, node)
  return rest
}

/** The language whose texts a module holds: `*` for a whole topic, null for other modules. */
export function languageOf(id) {
  const file = posix(id)
  if (file.startsWith(`\0${PREFIX}`))
    return OTHERS.find((name) => file.endsWith(`/${name}`)) ?? null
  const element = OTHERS.find((name) => file.endsWith(`/${elementFile(name)}`))
  if (element) return element
  if (!Object.values(TOPICS).some((dir) => file.startsWith(`${dir}/`))) return null
  const part = PART.exec(file)?.[1]
  if (part) return part
  const path = file.split("?")[0]
  const main = LANGUAGES.find((name) => path.endsWith(`/${name}.js`))
  if (main) return main
  return Object.values(TOPICS).some((dir) => topicFiles(dir).includes(path)) ? "*" : null
}

/** What is wrong with where the texts ended up: whole topics, and languages outside their own chunk. */
export function misplacedTexts(chunks) {
  const wrong = []
  for (const chunk of chunks)
    for (const [id, module] of Object.entries(chunk.modules)) {
      const language = module.renderedLength ? languageOf(id) : null
      if (!language || language === "en" || chunk.name === textsChunk(id)) continue
      const file = posix(id).split("/src/").at(-1)
      wrong.push(
        language === "*"
          ? `${file} is imported whole; ask for its texts through translate()`
          : `${file} is in the chunk ${chunk.name}`,
      )
    }
  return wrong
}

/** The chunk of a module with texts of another language than English. */
export function textsChunk(id) {
  const language = languageOf(id)
  return language && language !== "*" && language !== "en" ? `texts-${language}` : null
}

export function texts({ split = false } = {}) {
  return {
    name: "kt-texts",
    resolveId(id) {
      return id.startsWith(PREFIX) ? `\0${id}` : null
    },
    configureServer(server) {
      const reload = (file) => {
        if (!Object.values(TOPICS).some((dir) => posix(file).startsWith(`${dir}/`))) return
        server.moduleGraph.invalidateAll()
        server.ws.send({ type: "full-reload" })
      }
      server.watcher.on("add", reload).on("unlink", reload)
    },
    load(id) {
      if (!id.startsWith(`\0${PREFIX}`)) return null
      const code = virtualModule(id.slice(PREFIX.length + 1))
      if (code === null) this.error(`unknown texts: ${id.slice(1)}`)
      return code
    },
    transform(code, id) {
      const language = PART.exec(id)?.[1]
      if (!language) return null
      const texts = textsOf(code, this.parse(code), language)
      if (texts === null)
        this.error(`${id.split("?")[0]} is not a topic: export default { en: { … }, ja: { … }, … }`)
      return { code: texts, map: null }
    },
    generateBundle(_options, bundle) {
      if (!split) return
      const wrong = misplacedTexts(Object.values(bundle).filter((file) => file.type === "chunk"))
      if (wrong.length)
        this.error(`texts of other languages load too early:\n  ${wrong.join("\n  ")}`)
    },
  }
}
