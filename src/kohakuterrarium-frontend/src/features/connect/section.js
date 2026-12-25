import { registerSettingsSection } from "@/features/settings/store/settingsSectionRegistry"
import { lazyView } from "@/platform/pageVersion/lazyView"

const ConnectSection = lazyView(() => import("@/features/connect/settings/ConnectSection.vue"), {
  prefetch: false,
})

/** Put Claude Code, Codex, agy and others among the sections of Settings. */
export function registerConnectSection() {
  registerSettingsSection({
    id: "connect",
    labelKey: "programs.section",
    descriptionKey: "programs.about",
    icon: "i-carbon-partnership",
    group: "agents",
    order: 50,
    component: ConnectSection,
  })
}
