/**
 * The entries of a list of modules. Plugins that name the same `group` are one thing to the
 * user: one entry, with a switch for each of them. One with `listed: false` is not shown.
 */

const said = (t, key, fallback) => {
  const text = t(key)
  return text === key ? fallback : text
}

/** `[{ key, group, modules }]`; a group stands where its first plugin does. */
export function moduleEntries(modules) {
  const entries = new Map()
  for (const module of modules) {
    if (module.listed === false) continue
    const key = module.group ? `group:${module.group}` : `${module.type}:${module.name}`
    if (!entries.has(key)) entries.set(key, { key, group: module.group || "", modules: [] })
    entries.get(key).modules.push(module)
  }
  for (const entry of entries.values())
    entry.modules.sort((a, b) => (a.group_order || 0) - (b.group_order || 0))
  return [...entries.values()]
}

/** What a group is called; one that KT has no words for is called as its plugins say. */
export const groupName = (group, t) => said(t, `settings.moduleGroup.${group}.label`, group)

export const groupAbout = (group, t) => said(t, `settings.moduleGroup.${group}.doc`, "")

/** What a module is called where it stands: a part of a group has a name inside it. */
export function partName(module, t) {
  if (!module.group) return module.name
  return said(t, `settings.moduleInfo.plugin.${module.name}.part`, module.name)
}

/** What a plugin does now, or nothing where there are no words for it. */
export const standingText = (module, t) =>
  said(t, `settings.moduleInfo.plugin.${module.name}.standing.${module.standing}`, "")

/** `section` or `section/card`; the section of a package has a slash of its own. */
const PLACE = /^(ext:[^/]+\/[^/]+|[^/]+)(?:\/(.+))?$/

/** Sentences one after the other; those of Chinese and Japanese stand without a space. */
export const inARow = (sentences) =>
  sentences
    .filter(Boolean)
    .reduce((said, one) => said + (/[。！？]$/.test(said) ? "" : " ") + one, "")
    .trim()

/** Where the settings page has what a plugin needs: `{ section, anchor }`, or null. */
export function settingsPlace(module) {
  const [, section, anchor = ""] = PLACE.exec(module?.settings_at || "") || []
  return section ? { section, anchor } : null
}
