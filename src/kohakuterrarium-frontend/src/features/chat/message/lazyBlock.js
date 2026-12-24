/** A question that is no tool approval, in its usual form; it loads after the first screen. */

import { lazyTouch } from "@/platform/pageVersion/lazyTouch"

export const UIEventBlock = lazyTouch(() => import("@/features/chat/message/UIEventBlock.vue"))
