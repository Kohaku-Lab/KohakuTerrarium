import { lazyView } from "@/platform/pageVersion/lazyView"

/** The conversation of a sub-agent inside its call, whose rows may hold calls again. */
export const SubagentConversationPanel = lazyView(
  () => import("@/features/chat/subagent/SubagentConversationPanel.vue"),
)
