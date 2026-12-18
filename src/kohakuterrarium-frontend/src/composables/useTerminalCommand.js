/** Shared state and actions for the opt-in `kt` terminal command. */

import { computed, ref } from "vue"

import { appShimsAPI } from "@/utils/appShimsApi"
import { useI18n } from "@/utils/i18n"

/**
 * The terminal-command switch shown on the settings page and the
 * first-run card. `sourceDevelopment` gates the switch; `loadShims`
 * must be called once before `showTerminal` can become true.
 */
export function useTerminalCommand({ sourceDevelopment }) {
  const { t } = useI18n()

  const shims = ref({
    supported: false,
    installed: [],
    commands: [],
    target_dir: "",
    on_path: false,
  })
  const available = ref(false)
  const busy = ref(false)
  const error = ref("")
  const justChanged = ref(false)

  const terminalEnabled = computed(
    () =>
      shims.value.commands.length > 0 &&
      shims.value.installed.length === shims.value.commands.length,
  )
  const showTerminal = computed(
    () =>
      sourceDevelopment.value === false &&
      available.value &&
      shims.value.supported &&
      shims.value.local,
  )

  async function loadShims() {
    try {
      shims.value = await appShimsAPI.status()
      available.value = true
    } catch {
      available.value = false
    }
  }

  async function setTerminal(enabled) {
    busy.value = true
    error.value = ""
    try {
      shims.value = enabled
        ? await appShimsAPI.install({ addToPath: true })
        : await appShimsAPI.uninstall({ removeFromPath: true })
      justChanged.value = true
    } catch (err) {
      error.value = err.response?.data?.detail || t("settings.desktop.terminalFailed")
    } finally {
      busy.value = false
    }
  }

  return {
    shims,
    available,
    busy,
    error,
    justChanged,
    terminalEnabled,
    showTerminal,
    loadShims,
    setTerminal,
  }
}
