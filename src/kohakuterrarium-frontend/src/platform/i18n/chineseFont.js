/**
 * Noto Sans TC, which KT brings along for Traditional Chinese.
 *
 * Windows draws it in Microsoft JhengHei, half as strong as the Latin letters beside it and
 * without a medium weight. The style sheet only names the parts of the font; a browser asks
 * for those whose signs it draws, and for none where `--kt-font-han` (`style.css`) finds a
 * font of the computer first.
 */

import sheet from "@fontsource-variable/noto-sans-tc/wght.css?url"

/** Whether this is a computer whose own font may be too thin; phones, tablets and Macs have a good one. */
function isThin({ userAgent, maxTouchPoints } = navigator) {
  if (/Windows NT/.test(userAgent)) return true
  // A tablet with Android calls itself Linux when it asks for the pages of a computer.
  return /X11/.test(userAgent) && !maxTouchPoints
}

let isHere = false

/** Bring the font for a page in `locale`, if that needs one. */
export function bringFont(locale) {
  if (isHere || locale !== "zh-TW" || !isThin()) return
  isHere = true
  const link = document.createElement("link")
  link.rel = "stylesheet"
  link.href = sheet
  document.head.append(link)
}
