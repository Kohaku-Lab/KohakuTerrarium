/** The parts of connecting an agent that other pages show, loaded after their first screen. */

import { lazyView } from "@/platform/pageVersion/lazyView"

export const ConnectPanel = lazyView(() => import("@/features/connect/ConnectPanel.vue"))
export const ConnectTab = lazyView(() => import("@/features/connect/ConnectTab.vue"))
export const ConnectSection = lazyView(() => import("@/features/connect/ConnectSection.vue"), {
  prefetch: false,
})
