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

/** A key can be pasted; the pages where one is made are listed below the field. */
export const keySource = () =>
  source("key", { pages: [{ id: "openrouter", name: "OpenRouter", url: "https://or/keys" }] })

/** An own address, with the kinds of API it can have. */
export const addressSource = () =>
  source("address", {
    apis: {
      title: "Kind?",
      options: [
        { id: "", title: "By address" },
        { id: "anthropic", title: "Anthropic" },
      ],
    },
  })

/** A package KT recommends. */
export const offer = (name, extra = {}) => ({
  package: name,
  kind: "starter",
  state: "missing",
  title: `${name} title`,
  detail: `${name} detail`,
  state_text: `${name} state`,
  button: "Install",
  done: `${name} is here`,
  away: "No, thanks",
  look: "See what is in it",
  ...extra,
})

/** Something that KT installs for the user. */
export const install = (id, state, extra = {}) => ({
  id,
  name: id,
  package: `kt-${id}`,
  state,
  text: `${id} ${state}`,
  done: 0,
  total: 0,
  hidden: false,
  signing_in: false,
  signs_in_here: false,
  fault: "",
  problem: null,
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
    "subscriptions",
    "other",
    "recommended",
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
    other: [keySource(), addressSource()],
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
    starter: null,
    beginning: false,
    installs: [],
    attempt: null,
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
    texts: Object.fromEntries(
      ["title", "next", "finish", "leave", "remove"].map((name) => [name, said(name)]),
    ),
    ...extra,
  }
}
