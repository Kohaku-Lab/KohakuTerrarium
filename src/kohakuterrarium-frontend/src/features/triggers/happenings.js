/**
 * What happens on a phone and wakes a creature: `{ what, which?, between? }`, the rules of
 * `utils/timing/happenings.py`.
 */

import api from "@/platform/api/api"
import { hand } from "@/platform/device/phoneHands"

/** Those the app of KT tells of. */
export const HAPPENINGS = ["charging", "unplugged", "tag", "arrived", "left"]

/** What the name of one of them is that of; the others have none. */
export const NAMED = { tag: "tag", arrived: "place", left: "place" }

/** The keys of a trigger that say what happens. */
export const RULE = ["what", "which", "between"]

/** What a new time of day begins with. */
export const EVENING = ["18:00", "23:00"]

/** The rule of a trigger without its days; null for one that goes by a clock. */
export function happeningOf(trigger) {
  const given = { ...trigger, ...(trigger.options || {}) }
  if (!given.what) return null
  return Object.fromEntries(
    RULE.filter((key) => given[key]?.length).map((key) => [key, given[key]]),
  )
}

/** The names of the tags and places that were told of, the last one first: `{ tag, place }`. */
export async function knownNames() {
  const { data } = await api.get("/happenings")
  const known = { tag: new Set(), place: new Set() }
  for (const { what, which } of data.happenings) if (which) known[NAMED[what]]?.add(which)
  // On the phone itself also those where nothing has happened yet.
  for (const { name } of hand("places").places || []) known.place.add(name)
  return { tag: [...known.tag], place: [...known.place] }
}
