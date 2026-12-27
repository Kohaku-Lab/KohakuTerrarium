/** What the companies behind the providers are called in some languages, and what else they are found by. */

import NAMES from "../../../../../kohakuterrarium/llm/profiles/company_names.json"

// A second provider of one company, at its other site, has a number.
const known = (id) => NAMES[id] || NAMES[String(id || "").replace(/-\d+$/, "")]

/** `name` of the company `id`, as it is called in `locale`. */
export const nameIn = (locale, id, name) => known(id)?.[locale] || name

/** Everything else people type for the company `id`, in any language. */
export const alsoOf = (id) => {
  const { also, ...names } = known(id) || {}
  return [...Object.values(names), also].filter(Boolean).join(" ")
}

/** The names of all of them, for a search that leads to the providers. */
export const companyWords = () => Object.keys(NAMES).map(alsoOf)
