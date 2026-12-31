/**
 * The entries of a list of modules. Plugins that name the same `group` are one thing to the
 * user: one entry, with a switch for each of them. One with `listed: false` is not shown.
 * Tools that a plugin keeps from the model now are one entry as well, `held` by it.
 */

const said = (t, key, fallback) => {
  const text = t(key)
  return text === key ? fallback : text
}

/** The plugin of `modules` that keeps a tool from the model now, or null. */
export function holderOf(tool, modules) {
  const name = tool.held_back_by
  if (!name) return null
  return (
    modules.find((one) => one.type === "plugin" && one.name === name) || {
      type: "plugin",
      name,
    }
  )
}

/** Whether a user sees it in lists: not an unlisted plugin, nor a tool that one keeps back. */
export const isListed = (module, modules) =>
  module.listed !== false && holderOf(module, modules)?.listed !== false

/** `[{ key, group, held, modules }]`; a group stands where its first plugin does. */
export function moduleEntries(modules) {
  const entries = new Map()
  for (const module of modules) {
    if (module.listed === false) continue
    const { group = "", held_back_by: held = "" } = module
    const alone = held ? `held:${held}` : `${module.type}:${module.name}`
    const key = group ? `group:${group}` : alone
    if (!entries.has(key)) entries.set(key, { key, group, held, modules: [] })
    entries.get(key).modules.push(module)
  }
  for (const entry of entries.values())
    entry.modules.sort((a, b) => (a.group_order || 0) - (b.group_order || 0))
  return [...entries.values()]
}

/**
 * How many of `modules` there are to use now: without those a plugin keeps back, and without
 * tools and sub-agents that are switched off.
 */
export const countThere = (modules) =>
  moduleEntries(modules.filter((one) => one.type === "plugin" || one.enabled !== false)).filter(
    (entry) => !entry.held,
  ).length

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

/** Why tools are not there now: what the plugin that keeps them back says of itself. */
export const heldText = (plugin, t) =>
  standingText(plugin, t) || t("settings.moduleHeld", { name: plugin.name })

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
