/** The chips of the phone's New session sheet: whom to start and where. Pure functions. */

import { baseName } from "@/components/shell/history/historyRows"

const CHIPS = 4

function firstOf(items, key, limit) {
  const seen = new Set()
  return items
    .filter((item) => item?.[key] && !seen.has(item[key]) && seen.add(item[key]))
    .slice(0, limit)
}

/**
 * Creatures and recipes to offer as `{ configPath, kind, label }`: the one
 * started last, those of the latest sessions, and with neither the first of
 * the catalog. A `picked` one that is not among them comes first.
 */
export function whoChips({ picked = null, last = null, starts = [], catalog = [] }) {
  const named = (item) => item && { ...item, label: item.label || baseName(item.configPath) }
  const used = [last, ...starts]
  const known = used.some(Boolean)
    ? used
    : catalog.map((row) => ({ configPath: row.path, kind: "creature", label: row.name }))
  const chips = firstOf(known.map(named), "configPath", CHIPS)
  if (!picked?.configPath || chips.some((chip) => chip.configPath === picked.configPath)) {
    return chips
  }
  return [named(picked), ...chips].slice(0, CHIPS)
}

/** Folders with the same name also show the one they are in. */
function tellApart(chips) {
  const twice = (label) => chips.filter((chip) => chip.label === label).length > 1
  return chips.map((chip) => {
    const parent = baseName(chip.path.replace(/[\\/]+[^\\/]+[\\/]*$/, ""))
    return twice(chip.label) && parent ? { ...chip, label: `${parent}/${chip.label}` } : chip
  })
}

/**
 * Folders to offer as `{ path, label }`: the `preset` one, then projects; a
 * `picked` one that is not among them comes first.
 */
export function folderChips({ picked = "", preset = "", projects = [] }) {
  const folder = (path) => {
    const project = projects.find((p) => p.path === path)
    return path && { path, label: project?.name || baseName(path) || path }
  }
  const paths = [preset, ...projects.map((p) => p.path)]
  const chips = firstOf(paths.map(folder), "path", CHIPS)
  if (!picked || chips.some((chip) => chip.path === picked)) return tellApart(chips)
  return tellApart([folder(picked), ...chips].slice(0, CHIPS))
}
