/**
 * What the desktop app keeps itself (tray, start at login, shortcut), told to the server as
 * `kt.desktop.*`. What was set there for the user, by a Gem or an outside agent, is taken
 * over once in each app.
 */

import { ref } from "vue"

import {
  desktopCapabilities,
  getAutostart,
  getCloseToTray,
  getExplorerVerbs,
  getSummonShortcut,
  hasDesktopHost,
  setAutostart,
  setCloseToTray,
  setExplorerVerbs,
  setSummonShortcut,
} from "@/platform/desktop/hostBridge"
import { patchShellSetting, refreshShellSettings } from "@/platform/desktop/useShellSettings"
import {
  ensureUIPrefsLoaded,
  getHybridPrefSync,
  readLocalJsonPref,
  setEverywhereAt,
  setHybridPref,
  writeLocalJsonPref,
} from "@/platform/prefs/uiPrefs"

const PREFIX = "kt.desktop."
const TAKEN = "kt.desktop.taken"

const flag = (value) => value === true || value === "true"
const inShell = (key, otherwise, parse) => ({
  read: async (shell) => shell?.[key] ?? null,
  write: (value) => patchShellSetting({ [key]: value == null ? otherwise : parse(value) }),
})

const CHOICES = {
  closeToTray: { read: getCloseToTray, write: (value) => setCloseToTray(flag(value)) },
  autostart: { read: getAutostart, write: (value) => setAutostart(flag(value)) },
  explorerVerbs: { read: getExplorerVerbs, write: (value) => setExplorerVerbs(flag(value)) },
  summonShortcut: { read: getSummonShortcut, write: (value) => setSummonShortcut(value || null) },
  startHidden: inShell("startHidden", false, flag),
  keepAwake: inShell("keepAwake", "running", String),
  restorePopouts: inShell("restorePopouts", true, flag),
  notifyActions: inShell("notifyActions", false, flag),
  windowMaterial: inShell("windowMaterial", "none", String),
}

/** Counts up when values were taken over; who shows them reads them again. */
export const desktopChoicesTaken = ref(0)

/** What this shell has no use for, by what it says it can do. */
function lacking(can) {
  const lacks = new Set()
  if (can?.explorerVerbs !== true) lacks.add("explorerVerbs")
  if (can?.summonShortcut === false) lacks.add("summonShortcut")
  if (can?.sourceDevelopment === true) lacks.add("autostart")
  return lacks
}

async function takeAndTell() {
  if (!hasDesktopHost()) return
  await ensureUIPrefsLoaded()
  const lacks = lacking(await desktopCapabilities())
  const choices = Object.entries(CHOICES).filter(([key]) => !lacks.has(key))
  const taken = readLocalJsonPref(TAKEN, null) || {}
  const due = choices.filter(([key]) => setEverywhereAt(PREFIX + key) > (taken[key] || 0))
  for (const [key, { write }] of due) {
    taken[key] = setEverywhereAt(PREFIX + key)
    await write(getHybridPrefSync(PREFIX + key))
  }
  if (due.length) writeLocalJsonPref(TAKEN, taken)
  const shell = await refreshShellSettings()
  const now = await Promise.all(choices.map(async ([key, { read }]) => [key, await read(shell)]))
  for (const key of lacks) now.push([key, null])
  for (const [key, value] of now)
    // Set again meanwhile: the next run takes it.
    if (setEverywhereAt(PREFIX + key) <= (taken[key] || 0) || lacks.has(key))
      if (value !== null || getHybridPrefSync(PREFIX + key) !== null)
        setHybridPref(PREFIX + key, value)
  if (due.length) desktopChoicesTaken.value++
}

let running = Promise.resolve()

/**
 * Take over what was set for the user since the last time, then tell the server what this
 * app has now. One run at a time.
 */
export function syncDesktopChoices() {
  running = running.then(takeAndTell).catch(() => {})
  return running
}
