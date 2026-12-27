import { readdirSync, readFileSync, statSync } from "node:fs"
import { join, relative } from "node:path"

import { describe, expect, it } from "vitest"

const AREAS = ["design", "features", "ext", "platform"]

/** Where a text has a size outside the scale, by a part of the path. */
const OWN_SIZES = [
  // The phone layout sets its sizes for a finger and a hand's distance.
  "/touch/",
  "/phone/",
  "features/chat/composer/AttachSheet.vue",
  "features/chat/who/StripTabs.vue",
  "features/files/choosing/FolderSheet.vue",
  // Drawn in the units of a graph, which is zoomed: signs on its cards, the small preview.
  "features/graph/canvas/nodes/",
  "features/graph/views/flow/",
  "features/graph/views/tiers/",
  "features/lab/shared/LabMiniGraph.vue",
  // Rows and columns of a terminal.
  "features/chat/widgets/ktui/",
  // A field nobody sees.
  "platform/clipboard/clipboard.js",
]

/** Capitals that are no style of a label: a code somebody types, initials in a face, the style sheet of pages. */
const OWN_CAPITALS = [
  "features/accounts/hosts/fields/PageCode.vue",
  "features/chat/room/RoomFace.vue",
  "features/session/chat/columns/ConversationRail.vue",
  "features/pageFrame/page/gems/kohaku-gems.css",
]

const CAPITALS = /(?<!first-letter:)(?<![\w-])uppercase(?![\w-])/
const UTILITY = /(?<![\w-])text-(?:xs|sm|base|lg|xl|\[[\d.]+(?:px|rem|em)\])(?![\w-])/g
const LITERAL = /font-size: *([\d.]+)(px|rem)/g
// From here on it is a sign, not a text.
const SIGN_PX = 18

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) return files(path)
    return /\.(vue|js|css)$/.test(name) && !/\.test\.js$/.test(name) ? [path] : []
  })
}

function ownSizes(source) {
  const literals = [...source.matchAll(LITERAL)]
    .filter(([, size, unit]) => Number(size) * (unit === "rem" ? 16 : 1) < SIGN_PX)
    .map(([text]) => text)
  return [...(source.match(UTILITY) || []), ...literals]
}

describe("the scale of text sizes", () => {
  it("is used by every text of the page: kt-text-<role>, or --kt-fs-<role> in a style", () => {
    const found = AREAS.flatMap((area) => files(join("src", area)))
      .map((path) => [relative("src", path).replaceAll("\\", "/"), path])
      .filter(([name]) => !OWN_SIZES.some((part) => name.includes(part)))
      .flatMap(([name, path]) =>
        ownSizes(readFileSync(path, "utf8")).map((size) => `${name}: ${size}`),
      )
    expect(found).toEqual([])
  })

  it("comes without forced capitals: a label is shown as it is written", () => {
    const found = AREAS.flatMap((area) => files(join("src", area)))
      .filter((path) => CAPITALS.test(readFileSync(path, "utf8")))
      .map((path) => relative("src", path).replaceAll("\\", "/"))
    expect(found.sort()).toEqual([...OWN_CAPITALS].sort())
  })

  it.each([
    ['class="text-xs"', 1],
    ['class="sm:text-[13px]"', 1],
    ["font-size: 0.75rem;", 1],
    ['class="kt-text-body text-2xl text-warm-500"', 0],
    ["font-size: var(--kt-fs-body);", 0],
  ])("reads %s as %i sizes of its own", (source, count) => {
    expect(ownSizes(source)).toHaveLength(count)
  })
})
