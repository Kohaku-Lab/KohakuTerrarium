import { overlays } from "@/ext/overlay/overlays"
import { registerSettingsSection } from "@/features/settings/store/settingsSectionRegistry"
import { lazyView } from "@/platform/pageVersion/lazyView"

const OverlaysSettings = lazyView(() => import("@/ext/overlay/OverlaysSettings.vue"), {
  prefetch: () => overlays.size > 0,
})

export const OVERLAY_SETTINGS_ID = "overlays"

/** Add the "Overlays" settings section; it shows only while an overlay is registered. */
export function registerOverlaySettings() {
  registerSettingsSection({
    id: OVERLAY_SETTINGS_ID,
    label: "Overlays",
    labelKey: "overlays.section.title",
    order: 95,
    component: OverlaysSettings,
    visible: () => overlays.size > 0,
  })
}
