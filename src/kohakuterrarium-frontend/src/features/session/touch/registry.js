/**
 * What a phone draws in its own way: widgets whose sheet has a body of its own,
 * and side views and session tabs that are whole pages, header included. All
 * others are the ones of `model/registry.js`.
 */

import TouchPage from "@/features/shell/touch/TouchPage.vue"
import { lazyView } from "@/platform/pageVersion/lazyView"

const lazy = (loader) => lazyView(loader, { prefetch: false })
const page = (loader) =>
  lazyView(loader, { prefetch: false, frame: TouchPage, frameProps: { testId: "part-page" } })

export const TOUCH_WIDGETS = {
  jobs: lazy(() => import("./work/JobsList.vue")),
  drives: lazy(() => import("./drives/DriveList.vue")),
  canvas: lazy(() => import("./canvas/PearlList.vue")),
}

export const TOUCH_TABS = {
  graph: page(() => import("./graph/GraphPage.vue")),
}

export const TOUCH_PAGES = {
  job: page(() => import("./work/JobPage.vue")),
  drive: page(() => import("./drives/DrivePage.vue")),
  newDrive: page(() => import("./drives/NewDrivePage.vue")),
  files: page(() => import("./files/FilesPage.vue")),
  diff: page(() => import("./files/DiffPage.vue")),
  canvas: page(() => import("./canvas/PearlPage.vue")),
  file: page(() => import("./files/FilePage.vue")),
}
