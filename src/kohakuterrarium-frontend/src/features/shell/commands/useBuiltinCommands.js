/** The commands the search of every page has. Called once from App.vue; a session registers its own. */

import { watch } from "vue"

import { toggleHud } from "@/ext/hud"
import { usePaletteStore } from "@/features/shell/palette/palette"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"

export function useBuiltinCommands() {
  const palette = usePaletteStore()
  const { t } = useI18n()
  const { compact, columns } = useShellKind()
  const isPhone = () => compact.value && columns.value === 1

  // On a phone the panel would cover the page, and its Lab lists the same creatures.
  watch(
    () => !isPhone() && t("palette.hud"),
    (label) => {
      if (!label) return palette.unregister("hud:toggle")
      palette.register({
        id: "hud:toggle",
        label,
        icon: "i-carbon-dashboard",
        keywords: "agents hud overlay running creatures tokens",
        handler: () => toggleHud(),
      })
    },
    { immediate: true },
  )
}
