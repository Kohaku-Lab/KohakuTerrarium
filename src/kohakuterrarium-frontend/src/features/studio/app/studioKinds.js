/**
 * The kinds of thing Studio makes, in the order it offers them. Modules are
 * named by what they do for a creature (strings `studioApp.kind.<kind>.*`),
 * the Python base class stays an implementation detail.
 */

export const MODULE_KINDS = Object.freeze([
  { kind: "tools", icon: "i-carbon-tool-kit", accent: "text-iolite" },
  { kind: "subagents", icon: "i-carbon-bot", accent: "text-taaffeite" },
  { kind: "plugins", icon: "i-carbon-plug", accent: "text-amber" },
  { kind: "triggers", icon: "i-carbon-alarm", accent: "text-coral" },
  { kind: "inputs", icon: "i-carbon-login", accent: "text-aquamarine" },
  { kind: "outputs", icon: "i-carbon-logout", accent: "text-sage" },
])

export const CREATURE_ICON = "i-carbon-bee"

export function kindMeta(kind) {
  return (
    MODULE_KINDS.find((k) => k.kind === kind) || {
      kind,
      icon: "i-carbon-document",
      accent: "text-warm-500",
    }
  )
}

/**
 * The workspace's own modules in `summary` (files Studio can edit: under
 * `modules/<kind>/` or declared by its manifest), each tagged with its kind.
 */
export function workspaceModules(summary) {
  const out = []
  for (const { kind } of MODULE_KINDS) {
    for (const m of summary?.modules?.[kind] || []) {
      if (m.source === "workspace" || (m.editable && m.path)) out.push({ ...m, kind })
    }
  }
  return out
}

/** The name of a listed creature's folder, which it is opened by. */
export const folderOf = (creature) => creature.folder || creature.name

/** The same for a listed team. */
export const teamFolderOf = (team) =>
  String(team.path || team.name)
    .split(/[\\/]/)
    .filter(Boolean)
    .at(-1)

export const TERRARIUM_ICON = "i-carbon-network-4"

/** A short label for a workspace: a project, a package ref, or the folder name. */
export function workspaceLabel(summary, t) {
  if (!summary) return ""
  if (summary.is_project)
    return t(summary.own_project ? "studioApp.ws.mine" : "studioApp.ws.project")
  if (summary.ref_prefix === "@") return t("studioApp.ws.server")
  if (summary.ref_prefix) return summary.ref_prefix
  const parts = String(summary.root || "")
    .split(/[\\/]/)
    .filter(Boolean)
  return parts[parts.length - 1] || summary.root
}
