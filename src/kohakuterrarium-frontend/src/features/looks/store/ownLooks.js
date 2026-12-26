/**
 * KT's own looks by id, as `{id, name, color, given, loops, stills, files}`: `loops` by
 * name as `{columns, ms, width, height, tall}`, `stills` which frame stands for what
 * without movement, `files` the address of every picture by its name. A picture is fetched when it is drawn.
 */

import looks from "../../../../../kohakuterrarium/looks/looks.json"
import stills from "../../../../../kohakuterrarium/looks/stills.json"
import loops from "@/features/looks/pictures/girls/loops.json"

const pictures = import.meta.glob("../pictures/girls/*/*.webp", {
  eager: true,
  query: "?url&no-inline",
  import: "default",
})

export const ownLooks = new Map(
  Object.entries(looks).map(([id, look]) => [
    id,
    { id, ...look, loops: loops[id], stills: stills[id], files: {} },
  ]),
)
for (const [path, url] of Object.entries(pictures)) {
  const [id, file] = path.split("/").slice(-2)
  ownLooks.get(id).files[file.replace(".webp", "")] = url
}
