/**
 * Chunk names by when code is needed, for `advancedChunks` groups.
 *
 * - `startup`: what index.html needs before the first screen;
 * - `utilities`: the global sheets of main.js, which come after every
 *   component style and win over an equally specific one;
 * - `soon`: the parts the app draws right after the first screen, whatever is open;
 * - `touch`: what the first screen of a phone or a tablet adds to that;
 * - `desk`: what the first screen of a desktop adds to it. What two of these draw is `startup`;
 * - `desk-parts`: what views opened later share with it, which a phone loads with those;
 * - `pages`: what the pages of the navigation share with a session;
 * - `page-parts`: what they share with each other or with other views;
 * - `session`: what opening a session adds to that;
 * - `touch-session`: what a touch screen draws a session with;
 * - `dialogs`: the dialogs the first screen may open;
 * - `views`: what several other views share;
 * - `styles-session`, `styles-views`: the styles of the views opened from the first screen,
 *   which `vite-sheet-order.mjs` puts before the utilities;
 * - `element-plus`, `element-dialogs`, `element-pages`, `element-page-parts`,
 *   `element-session`, `element-views`: the parts of Element Plus for the first screen, its
 *   dialogs, both a session and the pages of the navigation, those pages alone, a touch
 *   screen or a session, and the rest.
 *
 * Without them the bundler makes one small chunk for every combination of
 * views that share a module, and opening a session asks for fifty files.
 */

const SESSION_SHELL = "/src/features/session/SessionShellV2.vue"
const SESSION_ROOTS = ["/src/features/shell/tabs/kinds/AttachTab.vue", SESSION_SHELL]

const TOUCH_SESSION = ["/src/features/session/touch/TouchSession.vue"]

/** What the first screen of a touch screen and of a desktop draws. */
export const SHELL_ROOTS = {
  touch: "/src/features/shell/touch/touchScreen.js",
  desk: "/src/features/shell/macro/desktopScreen.js",
}

/** Loaded with every page, so nothing of them may be in a chunk that brings a session or views. */
const SOON_ROOTS = [
  "/src/features/settings/remote/DeviceRequest.vue",
  "/src/features/gems/notices/notices.js",
  "/src/features/gems/stay/keepApp.js",
  "/src/features/gems/row/GemRows.vue",
  "/src/features/lab/cost/LabCostLine.vue",
  "/src/features/pointing/PagePointer.vue",
  "/src/features/symbionts/row/SymbiontRows.vue",
]

/** The pages one tap away from the first screen, which open without the code of a session. */
const PAGE_ROOTS = [
  "shell/tabs/kinds/SettingsTab",
  "shell/tabs/kinds/CatalogTab",
  "shell/tabs/kinds/SavedSessionsTab",
  "canvas/everywhere/PearlsPage",
].map((path) => `/src/features/${path}.vue`)

const DIALOGS = ["/src/design/dialog/laterDialogs.js"]

/** What is on the screen first, by its paths under `src`. */
export const FIRST_SCREEN = [
  "/main.js",
  ...[...Object.values(SHELL_ROOTS), ...SOON_ROOTS].map((root) => root.slice(4)),
]

const UTILITIES = ["uno.css", "/src/style.css", "/src/print.css"]

/** Where the lazily opened views are declared; their styles belong before the utilities. */
const VIEW_LISTS = [
  "/src/features/shell/macro/registerBuiltins.js",
  "/src/features/shell/touch/lazyParts.js",
  "/src/features/session/lazyTouch.js",
  "/src/features/session/loadShell.js",
  "/src/features/chat/message/lazyBlock.js",
  "/src/features/shell/newSession/lazyDialog.js",
  "/src/features/shell/newSession/lazySheets.js",
  "/src/features/shell/palette/lazyDialog.js",
  "/src/features/graph/lazyGraphSurface.js",
]

/** Libraries whose styles touch only their own markup, loaded with their code. */
const OWN_STYLES = /node_modules\/(vditor|@xterm)\//

const isElement = (id) => /node_modules\/(@element-plus|element-plus)\//.test(id)
const isStyle = (id) => /\.css($|\?)|[?&]type=style/.test(id)

/** The modules reached from `roots` through static imports. */
function reach(roots, getModuleInfo) {
  const seen = new Set()
  const queue = [...roots]
  while (queue.length) {
    const id = queue.pop()
    if (seen.has(id)) continue
    seen.add(id)
    queue.push(...(getModuleInfo(id)?.importedIds || []))
  }
  return seen
}

/** Name every module by its stage; `null` leaves it to the bundler. */
export function viewStages(ids, getModuleInfo) {
  const posix = (id) => id.replaceAll("\\", "/")
  const listed = (id, lists) => lists.some((list) => posix(id).endsWith(list))
  const ours = (id) => !posix(id).includes("/node_modules/")
  const entries = ids.filter((id) => getModuleInfo(id)?.isEntry)
  const from = (roots) =>
    reach(
      ids.filter((id) => listed(id, roots)),
      getModuleInfo,
    )
  const soon = from(SOON_ROOTS)
  const touch = from([SHELL_ROOTS.touch])
  const desk = from([SHELL_ROOTS.desk])
  const startup = reach(entries, getModuleInfo)
  // What two of these draw, and the few small styles of both shells, come with the start.
  const drawn = [touch, desk, soon]
  for (const id of new Set([...touch, ...desk]))
    if ((isStyle(id) && !isElement(posix(id))) || drawn.filter((part) => part.has(id)).length > 1)
      startup.add(id)
  const pages = from(PAGE_ROOTS)
  const session = from(SESSION_ROOTS)
  const touchSession = from(TOUCH_SESSION)
  const anySession = (id) => session.has(id) || touchSession.has(id)
  const openedFrom = (id, lists) =>
    getModuleInfo(id)?.dynamicImporters.some((other) => listed(other, lists))
  const dialogs = reach(
    ids.filter((id) => openedFrom(id, DIALOGS)),
    getModuleInfo,
  )
  const viewStyles = new Set(
    [
      ...reach(
        ids.filter(
          (id) => openedFrom(id, [...VIEW_LISTS, ...DIALOGS]) && !listed(id, [SESSION_SHELL]),
        ),
        getModuleInfo,
      ),
    ].filter((id) => isStyle(id) && !OWN_STYLES.test(posix(id))),
  )
  const views = new Map()
  const later = new Set()
  for (const root of ids) {
    if (startup.has(root) || !getModuleInfo(root)?.dynamicImporters.length) continue
    if (!ours(root)) continue
    for (const id of reach([root], getModuleInfo)) {
      views.set(id, (views.get(id) || 0) + 1)
      if (!listed(root, [SHELL_ROOTS.desk])) later.add(id)
    }
  }
  return (id) => {
    if (entries.includes(id)) return null
    if (isElement(posix(id))) {
      if (startup.has(id)) return "element-plus"
      if (dialogs.has(id)) return "element-dialogs"
      const inSession = touch.has(id) || desk.has(id) || anySession(id)
      if (pages.has(id)) return inSession ? "element-pages" : "element-page-parts"
      return inSession ? "element-session" : "element-views"
    }
    if (startup.has(id) && isStyle(id) && listed(id, UTILITIES)) return "utilities"
    if (startup.has(id)) return "startup"
    if (viewStyles.has(id)) return anySession(id) ? "styles-session" : "styles-views"
    if (soon.has(id)) return "soon"
    if (dialogs.has(id)) return "dialogs"
    if (touch.has(id)) return "touch"
    if (desk.has(id)) return later.has(id) ? "desk-parts" : "desk"
    if (pages.has(id) && anySession(id)) return "pages"
    if (pages.has(id) && views.get(id) > 1 && ours(id)) return "page-parts"
    if (session.has(id)) return "session"
    if (touchSession.has(id)) return "touch-session"
    return views.get(id) > 1 && ours(id) ? "views" : null
  }
}

/** Vite plugin that names the modules once they are all known; `group` goes last in the chunk groups. */
export function viewChunks() {
  let stage = () => null
  const only = (name) => (id) => (stage(id) === name ? name : null)
  return {
    plugin: {
      name: "kt-view-chunks",
      apply: "build",
      buildEnd() {
        stage = viewStages([...this.getModuleIds()], (id) => this.getModuleInfo(id))
      },
    },
    // A group also takes what its modules import, so the earlier stage comes first.
    groups: [
      { name: only("utilities"), priority: 6 },
      { name: only("element-plus"), priority: 5 },
      { name: only("startup"), priority: 3 },
      { name: only("element-dialogs"), priority: 2.9 },
      { name: only("element-pages"), priority: 2.85 },
      { name: only("element-page-parts"), priority: 2.75 },
      { name: only("element-session"), priority: 2.8 },
      { name: only("element-views"), priority: 1.5 },
      { name: only("styles-session"), priority: 2.7 },
      { name: only("styles-views"), priority: 2.7 },
      { name: only("soon"), priority: 2.65 },
      { name: only("dialogs"), priority: 2.6 },
      { name: only("touch"), priority: 2.5 },
      { name: only("desk-parts"), priority: 2.5 },
      { name: only("desk"), priority: 2.45 },
      { name: only("pages"), priority: 2.4 },
      { name: only("page-parts"), priority: 2.3 },
      { name: only("session"), priority: 2 },
      { name: only("touch-session"), priority: 1.8 },
      { name: only("views"), priority: 1 },
    ],
  }
}
