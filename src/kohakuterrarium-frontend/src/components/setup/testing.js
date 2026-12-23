/** The answers of a setup server, for the tests of its screens. */

export const said = (text, values = {}) => ({ key: "", values, text })

export const source = (kind, extra = {}) => ({
  id: kind,
  kind,
  provider: "",
  base_url: "",
  models: [],
  title: said(`${kind} title`),
  detail: said(`${kind} detail`),
  ...extra,
})

const option = (id) => ({ id, title: said(`${id} title`), detail: said(`${id} detail`) })

export function ownerView(extra = {}) {
  const texts = {}
  for (const name of [
    "title",
    "intro",
    "host",
    "found",
    "other",
    "demo_title",
    "demo",
    "tutorial_title",
    "tutorial",
  ])
    texts[name] = said(`text ${name}`)
  return {
    audience: "owner",
    needed: true,
    fresh: true,
    connected: false,
    model: "",
    searched: true,
    found: [],
    other: [source("key"), source("address")],
    start: { title: said("How to begin"), options: [option("ready"), option("own")] },
    approvals: {
      answered: false,
      chosen: "ask",
      title: said("Ask?"),
      detail: said("Whole KT"),
      options: [option("ask"), option("free")],
    },
    defaults: { creature_text: said("Creature: general") },
    logins: [],
    practice: "",
    texts,
    ...extra,
  }
}

export function lessonView(extra = {}, lesson = {}) {
  return {
    available: true,
    session_id: "s1",
    creature_id: "c1",
    demo: true,
    demo_text: said("written beforehand"),
    lesson: {
      id: "creature",
      number: 1,
      total: 5,
      last: false,
      done: false,
      title: said("Creatures"),
      say: said("A creature answers you."),
      step: "look",
      action: said("Ask"),
      ...lesson,
    },
    after: ["own_folder", "phone", "more"].map(option),
    texts: Object.fromEntries(
      ["title", "next", "finish", "leave", "remove"].map((name) => [name, said(name)]),
    ),
    ...extra,
  }
}
