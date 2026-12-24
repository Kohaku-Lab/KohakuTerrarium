/** What the browser shows as the address of a page of KT, so that it can be kept and opened again. */

import { pearlAddress } from "@/features/canvas/alone/pearlTab"

const PARAM = "open"

/** The address of the page `id`: of a pearl the link `places.js` reads, of every other the plain one. */
export function addressOf(id) {
  const { pathname, search, hash } = window.location
  const others = search
    .slice(1)
    .split("&")
    .filter((part) => part && !part.startsWith(`${PARAM}=`))
  const place = pearlAddress(id).replaceAll("%", "%25")
  const query = [...others, ...(place ? [`${PARAM}=${place}`] : [])].join("&")
  return pathname + (query && `?${query}`) + hash
}
