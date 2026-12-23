/** The palette commands every page has. Called once from App.vue; a session registers its own. */

import { watch } from "vue"

import { toggleHud } from "@/ext/hud"
import { useGemsStore } from "@/features/gems/store/gems"
import { usePaletteStore } from "@/features/shell/palette/palette"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"

export function useBuiltinCommands() {
  const palette = usePaletteStore()
  const tabs = useTabsStore()
  const gems = useGemsStore()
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

  watch(
    () => !gems.missing && t("palette.gemChat"),
    (label) =>
      label
        ? palette.register({
            id: "gems:chat",
            label,
            icon: "i-carbon-chat",
            keywords: "gem chat app discord telegram bot",
            handler: () => gems.openFirst({ chat: true }),
          })
        : palette.unregister("gems:chat"),
    { immediate: true },
  )

  watch(
    () => t("symbionts.invite"),
    (label) =>
      palette.register({
        id: "symbionts:invite",
        label,
        icon: "i-carbon-partnership",
        keywords: "symbiont kt-link claude code codex outside agent",
        handler: () => tabs.openTab({ kind: "symbiont", id: "symbiont" }),
      }),
    { immediate: true },
  )
}
