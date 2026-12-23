/** Why a Gem woke, in the chat; apart from the Gem pages, which other hosts of the chat lack. */

import { lazyView } from "@/platform/pageVersion/lazyView"

export const WakeWords = lazyView(() => import("@/features/gems/diary/WakeWords.vue"))
