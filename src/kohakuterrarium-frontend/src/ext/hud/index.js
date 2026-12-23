import HudOverlay from "@/ext/hud/HudOverlay.vue"
import { HUD_KEY } from "@/ext/hud/hudModel"
import { registerOverlay, toggleOverlay } from "@/ext/overlay/overlays"
import { useI18n } from "@/platform/i18n/i18n"

/** Add the agents HUD to the overlay registry: a desktop window where the shell has them, else in the app. */
export function registerHud() {
  registerOverlay({
    key: HUD_KEY,
    pkg: "KohakuTerrarium",
    id: "hud",
    label: () => useI18n().t("hud.title"),
    component: HudOverlay,
    options: {
      surface: "window",
      anchor: "top-right",
      width: 300,
      height: 380,
      defaultVisible: false,
      firstParty: true,
    },
  })
}

export function toggleHud() {
  toggleOverlay(HUD_KEY)
}
