/** What a creature is made of, as rows of `{ kind, name, about, own, entry }`; pure functions over its facts. */

import { habitText } from "@/features/studio/common/habits"
import { KINDS, isPart, isWaker } from "@/features/studio/design/kinds"

/** The first sentence of a description that is written for a model. */
export const firstSaid = (text) =>
  /^.*?(?:[.!?](?=\s|$)|[。！？])/s.exec(String(text || "").trim())?.[0] ||
  String(text || "").trim()

/** Whether an entry names code that was written here, for this creature or beside it. */
export const isOwnCode = (entry) =>
  entry?.type === "custom" && /^(\.\/|@\/|[^@])/.test(String(entry.module || ""))

const entryIn = (list, name) =>
  (list || []).find((one) => one?.name === name && !isWaker(one)) || null

/**
 * `effective` is what the creature comes to (`withDraft`), `config` its own, `skills` the
 * rows of the server or null before they are there, `find(kind, name)` a row of the catalog
 * with its words in the language of the page.
 */
export function madeOf({ effective, config, skills, find, t }) {
  const known = effective || {}
  const written = new Map((known.own_tools || []).map((one) => [one.name, one.description]))
  const wakers = new Set(known.wakers || [])
  const row = (kind, name, list, about) => {
    const entry = entryIn(list, name)
    return { kind, name, about, entry, own: isOwnCode(entry) }
  }
  const servers = (known.mcp_servers || []).map((name) => ({
    kind: "servers",
    name,
    about: t("design.server.about"),
    entry: entryIn(config.mcp_servers, name),
    own: false,
  }))
  const plugins = (known.plugins || [])
    .filter(Boolean)
    .filter((name) => isPart({ name, ...find("plugins", name) }))
  return {
    tools: [
      ...(known.tools || [])
        .filter((name) => !wakers.has(name))
        .map((name) =>
          row(
            "tools",
            name,
            config.tools,
            firstSaid(written.get(name) || find("tools", name)?.description),
          ),
        ),
      ...servers,
    ],
    subagents: (known.subagents || []).map((name) =>
      row("subagents", name, config.subagents, firstSaid(find("subagents", name)?.description)),
    ),
    skills: skillsOf(skills, config),
    plugins: plugins.map((name) => {
      const plugin = find("plugins", name)
      return row(
        "plugins",
        name,
        config.plugins,
        plugin ? habitText(plugin, known.plugin_options?.[name], t) : "",
      )
    }),
  }
}

/** Its own skills, and those of packages its config asks for; the user's own are not part of it. */
function skillsOf(skills, config) {
  const asked = new Set(config.skills || [])
  return (skills || [])
    .filter(
      (one) =>
        one.origin === "creature" ||
        (one.origin.startsWith("package") && (asked.has(one.name) || asked.has("*"))),
    )
    .map((one) => ({
      kind: "skills",
      name: one.name,
      about: firstSaid(one.description),
      own: one.origin === "creature",
      entry: null,
      skill: one,
    }))
}

export const emptyMade = () => Object.fromEntries(KINDS.map((one) => [one.id, []]))
