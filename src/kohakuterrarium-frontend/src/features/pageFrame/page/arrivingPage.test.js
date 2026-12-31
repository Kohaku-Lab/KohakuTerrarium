/**
 * Fault it catches: a page that is shown while it arrives is cut within a tag, so that a link
 * that calls elsewhere, or a file by its place on the disk, reaches the frame as it was written.
 */
import { beforeAll, describe, expect, it } from "vitest"

import { pieceText } from "../appDocument.js"
import { arrivingPage, pageFeed } from "./arrivingPage.js"
import { gemsReady, wantsGems } from "./gems/gems.js"

const FOLDER = {
  base: "https://kt.test/api/files/beside/key/",
  own: "a/page.html",
  root: "D:/work/",
}
const GEMS = '<link rel="stylesheet" href="kohaku-gems">'
const SHADOW = '<div><template shadowrootmode="open"><b>x</b></template></div>'
const FRAME = '<iframe srcdoc="<b>y</b>"></iframe>'
const REST =
  `<!doctype html><title>a > b ${GEMS}</title><link rel="prerender" href="//away.test/">\n` +
  `<!-- ${GEMS} --> <img alt="a > b" src="../film.png"><p>1 < 2</p>${GEMS}` +
  `<script>const page = '${GEMS}<!-- '; if (1<2) go("</p>")</script ><STYLE>p > a ` +
  `{ background: url( ../film.png ) }</STYLE><textarea><p>${GEMS}</textarea>${GEMS}` +
  `<LINK href="//away.test/" rel='dns-prefetch  preconnect'><a href=../film.png>end` +
  `<link title="<p>" data-a='>' rel=preconnect><link title='>"' rel="pre&#99;onnect">`

/** What the frame gets of `html` when it comes in parts of `size`, and in how many pieces. */
async function arrives(html, size) {
  const page = arrivingPage()
  let hasGems = false
  const next = pageFeed(page, (text) => {
    const shown = pieceText(text, FOLDER, hasGems)
    hasGems ||= wantsGems(text)
    return { text: shown, names: {} }
  })
  const got = []
  const reading = (async () => {
    for (let at = { piece: 0, from: 0 }; at; at = got.at(-1).next) got.push(await next(at))
  })()
  for (let from = 0; from < html.length; from += size) {
    page.add(html.slice(from, from + size))
    for (let i = 0; i < 9; i++) await null
  }
  page.end()
  await reading
  expect(await page.whole).toBe(html)
  return [got.map((one) => one.text).join(""), got.length]
}

describe("a page that arrives in parts", () => {
  beforeAll(() => gemsReady(GEMS))

  it.each([
    ["with every kind of tag", REST],
    ["with a shadow, and a frame behind it", SHADOW + REST + FRAME + SHADOW],
    ["with a shadow and no frame", SHADOW + REST],
    ["with a comment that has no end", `${REST}<!-- ${GEMS}`],
    ["with a script that has no end", `${REST}<script>${GEMS}`],
  ])("%s is shown as when it is here as a whole", async (_name, html) => {
    const whole = pieceText(html, FOLDER)
    expect(whole).not.toMatch(/prerender|preconnect|&#99|="\.\.\/film/)
    for (let size = 1; size < 80; size++) expect((await arrives(html, size))[0]).toBe(whole)
    expect((await arrives(REST, 9))[1]).toBeGreaterThan(8)
  })

  it("gives nothing for a place that the frame cannot have come to", async () => {
    const page = arrivingPage()
    page.add("<p>a</p>")
    page.end()
    const next = pageFeed(page, (text) => ({ text, names: {} }))
    for (const at of [{ piece: 1e9, from: 0 }, { piece: "0", from: 0 }, { piece: 0, from: -1 }, {}])
      expect(await next(at)).toBe(null)
    expect((await next({ piece: 0, from: 0 })).text).toBe("<p>a</p>")
  })
})
