import { lazyView } from "@/platform/pageVersion/lazyView"

/** The graph surface as the lab shows it: loaded after the lab itself. */
export const GraphSurface = lazyView(() => import("./GraphSurface.vue"))
