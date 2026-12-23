import { lazyView } from "@/platform/pageVersion/lazyView"

/** The Markdown editor, loaded when a Markdown file is edited. */
export const VditorEditor = lazyView(() => import("./VditorEditor.vue"), { prefetch: false })
