// @vitest-environment node
/** The noun after a number says one thing for 1 and several for 2; a creature is never called an agent. */

import { beforeAll, describe, expect, it } from "vitest"

import { loadLocale, messages, sessionMessages } from "@/platform/i18n/locales"
import english from "virtual:kt-texts/session/en"
import deletionEnglish from "virtual:kt-texts/deletion/en"
import gemsEnglish from "virtual:kt-texts/gems/en"
import settingsEnglish from "virtual:kt-texts/settings/en"

const SEVERAL = {
  en: /(?<![\d.,])1 (?:[a-z-]+ ){0,2}(?:creatures|sub-agents|agents|forks|messages|turns|calls|results|tools|modules|packages|sites|restarts|requests|accounts|options|knobs|lines|files|sessions|things)\b/,
  de: /(?<![\d.,])1 (?:[a-zäöüß]+ )?(?:Kreaturen|Sub-Agenten|Agenten|Abzweigungen|Nachrichten|Runden|Werkzeugaufrufe|Hintergrundergebnisse|Module|Pakete|Standorte|Neustarts|Anfragen|Konten|Optionen|Zeilen|Dateien|Sitzungen|Dinge)(?![\wäöüß])/,
}
// Shown for two or more only: a text of its own says one, or the place asks first.
const NEVER_ONE = new Set([
  "chat.inlineUi.firstRows",
  "graph.confirm.splits",
  "node.crashed.toldMany",
  "node.cutOff.toldMany",
  "node.ended.toldMany",
  "pearl.delete.sessions",
  "sessionDelete.several.ask",
  "recentlyDeleted.askMany",
  "status.left.many",
  "touch.ask.readAll",
  "touch.graph.splits",
  "touch.session.waitBelow",
])

const WORDS = { kind: "tool", name: "ada" }
const one = new Proxy(WORDS, { get: (words, name) => words[name] ?? 1 })
const said = (text) =>
  typeof text === "function" ? text(one) : text.replace(/\{(\w+)\}/g, (_, name) => one[name])
let tables

beforeAll(async () => {
  await loadLocale("de")
  tables = {
    en: { ...messages.en, ...english, ...deletionEnglish, ...gemsEnglish, ...settingsEnglish },
    de: { ...messages.de, ...sessionMessages.de },
  }
})

describe.each(["en", "de"])("%s", (language) => {
  it("counts one as one", () => {
    const wrong = Object.entries(tables[language])
      .filter(([key, text]) => !NEVER_ONE.has(key) && SEVERAL[language].test(said(text)))
      .map(([key, text]) => `${key}: ${said(text)}`)
    expect(wrong).toEqual([])
  })
})

// Agents that run outside KT, what a creature or a sub-agent is, and words a search understands.
// `ssh-agent` is the name of a program.
const REAL_AGENTS =
  /^(?:guests\.|chat\.given\.opens$|programs\.|remote\.(?:part\.)?agents\b|settings\.desc\.remote$|audit\.reach\.agents\.|find\.words\.|people\.first$|setup\.(?:after\.agents|programs)\.|settings\.moduleInfo\.plugin\.sandbox\.gap\.harness\.|studioApp\.(?:overview\.creatureHint|kind\.subagents\.what)$)/

it("calls a creature a creature", () => {
  const agents = Object.entries(tables.en)
    .filter(
      ([key, text]) => !REAL_AGENTS.test(key) && /(?<!sub-|ssh-)\bagents?\b/i.test(said(text)),
    )
    .map(([key]) => key)
  expect(agents).toEqual([])
})
