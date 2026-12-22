import { useShellKind } from "@/composables/useShellKind"
import { lazyView } from "@/utils/lazyView"

const lazyPart = (loader) => lazyView(loader, { prefetch: () => useShellKind().compact.value })

// Parts of the touch screens that bring the code highlighter, which the first screen does without.

/** The new session sheet. */
export const NewSessionSheet = lazyPart(
  () => import("@/components/shell/newSession/touch/NewSessionSheet.vue"),
)

/** A question of a creature that is no tool approval, in its usual form. */
export const UIEventBlock = lazyPart(() => import("@/components/chat/UIEventBlock.vue"))
