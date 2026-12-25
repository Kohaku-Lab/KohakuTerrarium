import { ConnectPanel, ConnectSection } from "@/features/connect/lazy"
import { registerConnectPanel } from "@/state/connect/connectPanel"
import { registerSettingsSection } from "@/state/settings/settingsSectionRegistry"

/** Put Claude Code, Codex, agy and others among the sections of Settings, and give the graph their panel. */
export function registerConnect() {
  registerConnectPanel(ConnectPanel)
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
