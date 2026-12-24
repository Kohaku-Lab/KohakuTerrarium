/** The touch form of a session, which no desktop loads. */

import { lazyTouch } from "@/platform/pageVersion/lazyTouch"

export const TouchSession = lazyTouch(() => import("@/features/session/touch/TouchSession.vue"))
