/**
 * Chunk names by when code is needed, for `advancedChunks` groups.
 *
 * - `startup`: what index.html needs before the first screen, and the styles
 *   of the views opened from it;
 * - `utilities`: the global sheets of main.js, which come after every
 *   component style and win over an equally specific one;
 * - `touch`: what the first screen of a phone or a tablet adds to that;
 * - `session`: what opening a session adds to that;
 * - `views`: what several other views share.
 *
 * Without them the bundler makes one small chunk for every combination of
 * views that share a module, and opening a session asks for fifty files.
 */

const SESSION_SHELL = "/src/components/session-v2/SessionShellV2.vue"
const SESSION_ROOTS = ["/src/components/shell/tabs/AttachTab.vue", SESSION_SHELL]

const TOUCH_ROOTS = [
  "/src/components/shell/touch/TouchShell.vue",
  "/src/components/lab/touch/LabTouch.vue",
]

const UTILITIES = ["uno.css", "/src/style.css", "/src/print.css"]

/** Where the lazily opened views are declared; their styles belong before the utilities. */
const VIEW_LISTS = [
  "/src/components/shell/registerBuiltins.js",
  "/src/components/shell/touch/lazyParts.js",
  "/src/components/shell/newSession/lazyDialog.js",
  "/src/components/graph/lazyGraphSurface.js",
  "/src/stores/layoutPanels.js",
]

/** Libraries whose styles touch only their own markup, loaded with their code. */
const OWN_STYLES = /node_modules\/(vditor|@xterm)\//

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
  const startup = reach(entries, getModuleInfo)
  const touch = reach(
    ids.filter((id) => listed(id, TOUCH_ROOTS)),
    getModuleInfo,
  )
  const session = reach(
    ids.filter((id) => listed(id, SESSION_ROOTS)),
    getModuleInfo,
  )
  const viewStyles = new Set(
    [
      ...reach(
        ids.filter(
          (id) =>
            getModuleInfo(id)?.dynamicImporters.some((from) => listed(from, VIEW_LISTS)) &&
            !listed(id, [SESSION_SHELL]),
        ),
        getModuleInfo,
      ),
    ].filter((id) => isStyle(id) && !OWN_STYLES.test(posix(id))),
  )
  const views = new Map()
  for (const root of ids) {
    if (startup.has(root) || !getModuleInfo(root)?.dynamicImporters.length) continue
    if (!ours(root)) continue
    for (const id of reach([root], getModuleInfo)) views.set(id, (views.get(id) || 0) + 1)
  }
  return (id) => {
    if (entries.includes(id)) return null
    if (startup.has(id) && isStyle(id) && listed(id, UTILITIES)) return "utilities"
    if (viewStyles.has(id)) return "startup"
    if (startup.has(id)) return "startup"
    if (touch.has(id)) return "touch"
    if (session.has(id)) return "session"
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
      { name: only("startup"), priority: 3 },
      { name: only("touch"), priority: 2.5 },
      { name: only("session"), priority: 2 },
      { name: only("views"), priority: 1 },
    ],
  }
}
