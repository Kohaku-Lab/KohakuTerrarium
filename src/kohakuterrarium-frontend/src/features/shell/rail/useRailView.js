/**
 * Which list the Terrarium rail shows below the nav: the working folders
 * ("projects") or every live conversation ("running"). One module-level cell,
 * remembered per browser like the app mode.
 */

import { ref } from "vue"

import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

export const RAIL_VIEWS = ["projects", "running"]
const KEY = "kt.rail.view"

function read() {
  try {
    const raw = readLocalPref(KEY)
    return RAIL_VIEWS.includes(raw) ? raw : "projects"
  } catch {
    return "projects"
  }
}

const view = ref(read())

export function setRailView(next) {
  if (!RAIL_VIEWS.includes(next)) return
  view.value = next
  try {
    writeLocalPref(KEY, next)
  } catch {
    /* the view just isn't remembered */
  }
}

export function useRailView() {
  return { railView: view, setRailView }
}

export function _resetRailViewForTests() {
  view.value = read()
}
