/**
 * Vite plugin that gives a page the texts of one language at a time.
 *
 * A topic file holds one subject in every language:
 *
 *   export default { en: { "topic.key": "…" }, ja: { … }, … }
 *
 * Every file, or folder with an index.js, of a directory in `TOPICS` and of
 * the folders in it is a topic: being there registers it. `<file>?texts=<language>` is the part of
 * one language, and these modules put the parts together:
 *
 *   virtual:kt-texts/app/<language>      the main dictionary and the topics of the app
 *   virtual:kt-texts/session/<language>  the topics of the session shell
 *   virtual:kt-texts/settings/<language> the topics that only Settings shows
 *   virtual:kt-texts/gems/<language>     the topics that only Gems show
 *   virtual:kt-texts/accounts/<language> the topics that only the pages about accounts show
 *   virtual:kt-texts/studio/<language>   the topics that only the Studio app shows
 *   virtual:kt-texts/deletion/<language> the topics that only the question before a deletion shows
 *   virtual:kt-texts/modules/<language>  the words for tools and plugins, from the Python package
 *   virtual:kt-texts/failures/<language> what KT says of a failed tool call, from the Python package
 *   virtual:kt-texts/lessons/<language>  the words of the lessons on the pages, from the Python package
 *   virtual:kt-texts/start/en            the texts of the app the first screen can ask for
 *   virtual:kt-texts/loaders             language → loader of the same of all groups but the session, and of Element Plus's own texts, without English
 *   virtual:kt-texts/later               language → loader of all other texts, for the views opened later
 *   virtual:kt-texts/app-all             language → texts of the app, for a host with one file
 *
 * With `{ first: [paths under src] }`, the files the first screen starts from,
 * `start` and `later` part the texts (see `vite-first-words.mjs`), every language
 * but English is in chunks of its own, and the build fails when anything else
 * brings another language along. Without it everything is in `start`.
 *
 * With `{ whole: true }` the texts of a language are few modules and not one for each file,
 * for a host to which each module is a request (the tests).
 */

import { existsSync, readdirSync, readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"

import { LANGUAGES } from "../src/platform/i18n/languages.js"
import { asksForTexts, keysAskedFor, sourcesOf } from "./vite-first-words.mjs"

const posix = (id) => id.replaceAll("\\", "/")
const source = (path) => posix(fileURLToPath(new URL(`../src/${path}`, import.meta.url)))

const LOCALES = source("platform/i18n/locales")
const TOPICS = {
  app: LOCALES,
  session: source("platform/i18n/locales/session"),
  settings: `${LOCALES}/settings`,
  gems: `${LOCALES}/gems`,
  accounts: `${LOCALES}/accounts`,
  studio: `${LOCALES}/studio`,
  deletion: `${LOCALES}/deletion`,
}
const ofPython = (path) =>
  posix(fileURLToPath(new URL(`../../kohakuterrarium/${path}`, import.meta.url)))
/** Folders with a file of keys and texts per language, which the terminals read as well. */
const SHARED = {
  modules: ofPython("builtins/module_words"),
  failures: ofPython("builtins/tool_words"),
  lessons: ofPython("studio/lessons/texts"),
}
const wordsFile = (folder, language) => `${SHARED[folder]}/${language}.json`

/** Topics whose English comes with their page; another language has them from its start. */
const LATER = ["settings", "gems", "accounts", "studio", "deletion"]

const PREFIX = "virtual:kt-texts/"
const OF_SHARED = new RegExp(`^${PREFIX}(\\w+)/([\\w-]+)$`)
const PART = /\?(?:.*&)?texts=([\w-]+)/
const WHEN = /[?&]when=(start|later)/
const OTHERS = LANGUAGES.filter((language) => language !== "en")
const NOT_TOPICS = new Set(["index", "all", ...LANGUAGES].map((name) => `${name}.js`))

const elementFile = (language) => `element-plus/es/locale/lang/${language.toLowerCase()}.mjs`
const mainFile = (language) => `${LOCALES}/languages/${language}.js`

/** The topic files of a directory and of its folders, but for those that are a group of their own. */
export function topicFiles(dir) {
  const groups = Object.values(TOPICS)
  return readdirSync(dir, { withFileTypes: true })
    .flatMap((entry) => {
      const path = `${dir}/${entry.name}`
      if (entry.isDirectory()) {
        if (existsSync(`${path}/index.js`)) return `${path}/index.js`
        return groups.includes(path) ? [] : topicFiles(path)
      }
      const isTopic = /(?<!\.test)\.js$/.test(entry.name) && !NOT_TOPICS.has(entry.name)
      return isTopic ? path : []
    })
    .sort()
}

/**
 * A module that merges the default exports of `files`; a later file wins. A file whose
 * source `read` gives is a part of the module itself, any other is imported.
 */
function merged(files, read = () => null, parse = null) {
  const imports = new Set()
  const parts = files.map((file, i) => {
    const code = read(file)
    if (code === null) {
      imports.add(`import t${i} from ${JSON.stringify(file)}`)
      return `...t${i}`
    }
    const own = parse(code).body.filter((node) => node.type === "ImportDeclaration")
    for (const node of own) imports.add(code.slice(node.start, node.end))
    const rest = own.reduceRight(cut, code)
    return `...(() => {${rest.replace(/^export default\b/m, "return")}\n})()`
  })
  return `${[...imports].join("\n")}\nexport default { ${parts.join(",\n")} }`
}

/** The files with the texts of `group` in `language`; with `when`, those of the first screen or the others. */
function textFiles(group, language, when) {
  const query = when ? `&when=${when}` : ""
  const topics = topicFiles(TOPICS[group]).map((file) => `${file}?texts=${language}${query}`)
  if (group !== "app") return topics
  const part = when ? `?when=${when}` : ""
  const shared = Object.keys(SHARED).map((folder) => `${PREFIX}${folder}/${language}${part}`)
  return [`${mainFile(language)}${part}`, ...shared, ...topics]
}

const importAll = (files) => `Promise.all([${files.map((file) => `import("${file}")`).join(", ")}])`

const byLanguage = (languages, load) =>
  `export default {\n${languages.map((language) => `${JSON.stringify(language)}: () => ${load(language)}`).join(",\n")}\n}`

/**
 * The source of a virtual module; `split` parts the texts of the first screen from the
 * others, `read` and `parse` are those of `merged`.
 */
function virtualModule(name, split, read, parse) {
  const [group, language] = name.split("/")
  if ((group === "start" || group === "rest") && LANGUAGES.includes(language)) {
    const groups = language === "en" ? ["app"] : ["app", ...LATER]
    const when = split ? { start: "start", rest: "later" }[group] : null
    const files = groups.flatMap((one) => textFiles(one, language, when))
    return merged(files, read, parse)
  }
  if (language && TOPICS[group] && LANGUAGES.includes(language)) {
    return merged(textFiles(group, language), read, parse)
  }
  if (name === "loaders")
    return byLanguage(
      OTHERS,
      (language) =>
        `${importAll([`${PREFIX}start/${language}`, elementFile(language)])}.then(([app, element]) => ({ app: app.default, element: element.default }))`,
    )
  if (name === "later")
    return byLanguage(LANGUAGES, (language) => {
      const parts = split ? [`${PREFIX}rest/${language}`] : []
      if (language !== "en") parts.push(`${PREFIX}session/${language}`)
      const app = split ? "parts[0].default" : "{}"
      const session = language === "en" ? "" : ", session: parts.at(-1).default"
      return `${importAll(parts)}.then((parts) => ({ app: ${app}${session} }))`
    })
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

/**
 * The source of a file with texts, left with those whose key `keep` accepts. `fixed` keeps
 * what has no plain key as well. Null when it has no table.
 */
export function textsWhere(code, ast, keep, fixed) {
  const table = ast.body.find((node) => node.type === "ExportDefaultDeclaration")?.declaration
  const texts = table?.type === "ParenthesizedExpression" ? table.expression : table
  if (texts?.type !== "ObjectExpression") return null
  return texts.properties
    .filter((property) => {
      const key = property.computed ? null : (property.key?.name ?? property.key?.value)
      return key == null ? !fixed : !keep(key)
    })
    .reduceRight((text, { start, end }) => {
      const comma = /^\s*,/.exec(text.slice(end))?.[0].length ?? 0
      return text.slice(0, start) + text.slice(end + comma)
    }, code)
}

/** The same source with `query` on its imports of the files that hold one language each. */
const askParts = (code, query) =>
  code.replace(
    new RegExp(`(from\\s*["']\\./(?:${LANGUAGES.join("|")}))(?:\\.js)?(["'])`, "g"),
    `$1.js?${query}$2`,
  )

/** The language whose texts a module holds: `*` for a whole topic, null for other modules. */
export function languageOf(id) {
  const file = posix(id)
  if (file.startsWith(`\0${PREFIX}`))
    return LANGUAGES.find((name) => file.split("?")[0].endsWith(`/${name}`)) ?? null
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

const OF_LATER = new RegExp(`^\0${PREFIX}(?:rest|session)/`)

/** The chunk of a module with texts of another language than English, or of any for later. */
export function textsChunk(id) {
  const language = languageOf(id)
  const file = posix(id)
  if (!language || language === "*") return null
  if (language === "en") return WHEN.exec(file)?.[1] === "later" ? "texts-en-later" : null
  const later =
    WHEN.exec(file)?.[1] === "later" || OF_LATER.test(file) || file.startsWith(`${TOPICS.session}/`)
  return `texts-${language}${later ? "-later" : ""}`
}

export function texts({ first = null, whole = false } = {}) {
  let scanned = null
  let asked = null
  const askedFor = (key) => {
    scanned ??= sourcesOf(first)
    asked ??= keysAskedFor(scanned.values())
    return asked(key)
  }
  const words = (folder, language) =>
    `export default ${readFileSync(wordsFile(folder, language), "utf8")}`
  /** The source behind an import of `merged`; null for a topic that is a folder. */
  const sourceOf = (context) => (file) => {
    const [, folder, shared] = OF_SHARED.exec(file) ?? []
    if (SHARED[folder]) return words(folder, shared)
    const [path, query] = file.split("?")
    if (path.endsWith("/index.js")) return null
    context.addWatchFile(path)
    const code = readFileSync(path, "utf8")
    const language = PART.exec(`?${query}`)?.[1]
    return language ? textsOf(code, context.parse(code), language) : code
  }
  return {
    name: "kt-texts",
    resolveId(id) {
      return id.startsWith(PREFIX) ? `\0${id}` : null
    },
    configureServer(server) {
      const reload = (file) => {
        const dirs = [...Object.values(TOPICS), ...Object.values(SHARED)]
        if (!dirs.some((dir) => posix(file).startsWith(`${dir}/`))) return
        server.moduleGraph.invalidateAll()
        server.ws.send({ type: "full-reload" })
      }
      server.watcher.add(Object.values(SHARED))
      server.watcher.on("add", reload).on("unlink", reload)
      server.watcher.on("change", (file) => file.endsWith(".json") && reload(file))
    },
    load(id) {
      if (!id.startsWith(`\0${PREFIX}`)) return null
      const name = id.slice(PREFIX.length + 1)
      const [, folder, language] = /^(\w+)\/([\w-]+)/.exec(name) ?? []
      if (SHARED[folder] && LANGUAGES.includes(language)) {
        this.addWatchFile(wordsFile(folder, language))
        return words(folder, language)
      }
      const read = whole ? [sourceOf(this), (code) => this.parse(code)] : []
      const code = virtualModule(name, Boolean(first), ...read)
      if (code === null) this.error(`unknown texts: ${id.slice(1)}`)
      return code
    },
    transform(code, id) {
      const language = PART.exec(id)?.[1]
      const when = WHEN.exec(id)?.[1]
      if (!language && !when) return null
      let texts = language ? textsOf(code, this.parse(code), language) : code
      if (texts === null)
        this.error(`${id.split("?")[0]} is not a topic: export default { en: { … }, ja: { … }, … }`)
      if (when) {
        const start = when === "start"
        texts =
          textsWhere(texts, this.parse(texts), (key) => askedFor(key) === start, start) ??
          askParts(texts, `when=${when}`)
      }
      return { code: texts, map: null }
    },
    generateBundle(_options, bundle) {
      if (!first) return
      const chunks = Object.values(bundle).filter((file) => file.type === "chunk")
      const missed = chunks
        .filter((chunk) => chunk.isEntry || chunk.name === "startup")
        .flatMap((chunk) => Object.keys(chunk.modules).map(posix))
        .filter((file) => asksForTexts(file) && !scanned.has(file))
      if (missed.length)
        this.error(`the first screen's texts were chosen without:\n  ${missed.join("\n  ")}`)
      const wrong = misplacedTexts(chunks)
      if (wrong.length)
        this.error(`texts of other languages load too early:\n  ${wrong.join("\n  ")}`)
    },
  }
}
