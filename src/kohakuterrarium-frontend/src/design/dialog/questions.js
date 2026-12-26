/**
 * The questions the first screen may ask over the page, whose code loads after it. They are
 * used as Element Plus's own `ElMessageBox`, which every other view imports itself.
 */

import { alsoAhead } from "@/platform/pageVersion/lazyView"

const load = () => import("@/design/dialog/elementQuestions")
alsoAhead(load)

const ask =
  (kind) =>
  async (...question) =>
    (await load()).default[kind](...question)

export const ElMessageBox = { alert: ask("alert"), confirm: ask("confirm"), prompt: ask("prompt") }
