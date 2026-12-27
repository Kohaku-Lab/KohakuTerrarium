import { ref, watch } from "vue"

import { programsAPI } from "@/state/connect/programsApi"
import { onThisPhone } from "@/platform/device/phoneApp"
import { useI18n } from "@/platform/i18n/i18n"

/** The providers that are a program with a login of its own, by the name of the provider. */
const PROGRAMS = new Set(["claude-code", "agy"])
export const isProgramName = (name) => PROGRAMS.has(name)

/**
 * Claude Code and Antigravity on the machine `node`, each with its state there. A program is asked
 * whether it is signed in, so that is done only where one of `backends` comes from its package, or
 * where KT installs the programs itself.
 */
export function usePrograms(node, backends) {
  const { locale } = useI18n()
  const rows = ref([])
  let asked = 0

  const isProgram = (backend) => backend.source === "package" && isProgramName(backend.name)
  const wanted = () => onThisPhone() || backends.value.some(isProgram)

  async function load() {
    const mine = ++asked
    if (!wanted()) return void (rows.value = [])
    const found = await programsAPI.list(locale.value, node.value).catch(() => null)
    if (mine === asked && found) rows.value = found.filter((one) => isProgramName(one.id))
  }
  watch([wanted, node, locale], load, { immediate: true })

  return { rows, load, isProgram }
}
