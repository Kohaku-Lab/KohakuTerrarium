import { registerSettingsSection } from "@/features/settings/store/settingsSectionRegistry"
import { useAuthStore } from "@/platform/hosts/auth"
import { lazyView } from "@/platform/pageVersion/lazyView"

const SetupSection = lazyView(() => import("@/features/setup/settings/SetupSection.vue"), {
  prefetch: false,
})

/** Put the first steps among the sections of Settings. */
export function registerSetupSection() {
  registerSettingsSection({
    id: "setup",
    labelKey: "setup.section",
    descriptionKey: "setup.sectionDesc",
    icon: "i-carbon-education",
    group: "system",
    order: 40,
    component: SetupSection,
    visible: () => useAuthStore().mayChangeHost,
  })
}
