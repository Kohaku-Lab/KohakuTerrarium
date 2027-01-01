import { defineStore } from "pinia"

import { appUpdateAPI } from "@/features/update/appUpdateApi"
import { followRuntimeChannel } from "@/features/update/shellUpdateChannel"
import {
  checkShellUpdate,
  desktopCapabilities,
  hasDesktopHost,
  installShellUpdate,
  keepShellUpdate,
} from "@/platform/desktop/hostBridge"
import { useShellSettings } from "@/platform/desktop/useShellSettings"
import { useHostsStore } from "@/platform/hosts/hosts"

export const RELEASES_URL = "https://github.com/Kohaku-Lab/KohakuTerrarium/releases"

/**
 * What the shell around this page can do when the app itself has changed since: `ahead`, the
 * version that takes over at its next start, or `older`, what to tell the user, with `why` the newer
 * one did not take over by itself.
 */
async function lookAtShell({ mode, shell }, asked) {
  // Another host's server tells of the app around it, which is not this one.
  if (!hasDesktopHost() || useHostsStore().activeHost) return {}
  const can = await desktopCapabilities()
  if (!can || can.sourceDevelopment) return {}
  const alone = mode === "auto-on-launch"
  if (can.shellUpdateAhead && mode && !alone) await keepShellUpdate(false)
  if (!shell || (mode === "manual" && !asked)) return {}
  await followRuntimeChannel(useShellSettings())
  let why = ""
  if (can.shellUpdateAhead && alone) {
    const kept = await keepShellUpdate(true)
    if (kept?.ready && !kept.held) return { ahead: kept.version }
    // Not published for this system yet, no network, or still on its way.
    if (kept && !kept.tried && !kept.held) return {}
    why = kept?.error || ""
  }
  const found = await checkShellUpdate()
  why = why || found?.failed || ""
  const told = { own: shell.version, release: shell.release, changed: shell.changed, why }
  if (found?.available)
    return {
      older: { ...told, version: found.version, installs: can.shellUpdateInstall !== false },
    }
  // One that cannot ask is older all the same; the download page has the newer one.
  return found && !found.error ? {} : { older: { ...told, version: "", installs: false } }
}

/** A newer release of KT, and a desktop app that has changed since the one here. */
export const useNewerAppStore = defineStore("newerApp", {
  state: () => ({ release: "", older: null, ahead: "", installing: false }),

  actions: {
    /** `asked`: the user pressed a button, so the shell is asked in every mode. */
    async load({ asked = false } = {}) {
      let told
      try {
        told = await appUpdateAPI.getNewer()
      } catch {
        // Not an install that updates itself, or not for this user.
        told = {}
      }
      this.release = told.release || ""
      const { older = null, ahead = "" } = await lookAtShell(told, asked)
      Object.assign(this, { older, ahead })
    },

    /** Install the newer shell and restart into it: `{ done, error }`. */
    async install() {
      this.installing = true
      try {
        return await installShellUpdate()
      } finally {
        this.installing = false
      }
    },
  },
})
