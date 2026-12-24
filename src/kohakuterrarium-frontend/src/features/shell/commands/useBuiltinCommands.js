/** The commands the search of every page has. Called once from App.vue; a session registers its own. */

import { watch } from "vue"

import { toggleHud } from "@/ext/hud"
import { usePaletteStore } from "@/features/shell/palette/palette"
import { useI18n } from "@/platform/i18n/i18n"

export function useBuiltinCommands() {
  const palette = usePaletteStore()
  const { t } = useI18n()

  watch(
    () => t("palette.hud"),
    (label) =>
      palette.register({
        id: "hud:toggle",
        label,
        icon: "i-carbon-dashboard",
        keywords: "agents hud overlay running creatures tokens",
        handler: () => toggleHud(),
      }),
    { immediate: true },
  )
}
