/**
 * What a phone draws in its own way: widgets whose sheet has a body of its own,
 * and side views and session tabs that are whole pages, header included. All
 * others are the ones
 * of `model/registry.js`.
 */

import { lazyView } from "@/utils/lazyView"

const lazy = (loader) => lazyView(loader, { prefetch: false })

export const TOUCH_WIDGETS = {
  jobs: lazy(() => import("./work/JobsList.vue")),
  drives: lazy(() => import("./drives/DriveList.vue")),
  canvas: lazy(() => import("./canvas/PearlList.vue")),
}

export const TOUCH_TABS = {
  graph: lazy(() => import("./graph/GraphPage.vue")),
}

export const TOUCH_PAGES = {
  job: lazy(() => import("./work/JobPage.vue")),
  drive: lazy(() => import("./drives/DrivePage.vue")),
  files: lazy(() => import("./files/FilesPage.vue")),
  diff: lazy(() => import("./files/DiffPage.vue")),
  canvas: lazy(() => import("./canvas/PearlPage.vue")),
  file: lazy(() => import("./files/FilePage.vue")),
}
