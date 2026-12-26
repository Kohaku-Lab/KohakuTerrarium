// @vitest-environment node
import { createGenerator } from "unocss"
import { expect, it } from "vitest"

import config from "../../../uno.config.js"

it("narrow: and tight: hold on a phone and in a narrow pane, and win over the plain class", async () => {
  const uno = await createGenerator(config)
  const { css } = await uno.generate("kt-pane grid-cols-3 narrow:grid-cols-2 tight:grid-cols-1", {
    preflights: false,
  })
  const at = (text) => {
    expect(css).toContain(text)
    return css.indexOf(text)
  }
  expect(css).toMatch(/\.kt-pane\{container:pane \/ inline-size/)
  const inPane = [at("(max-width: 48rem)"), at("(max-width: 40rem)")]
  const order = [at(".grid-cols-3{"), at("@media (max-width: 767.9px)"), ...inPane]
  expect(order).toEqual([...order].sort((a, b) => a - b))
  expect(css.match(/\.tight\\:grid-cols-1\{/g)).toHaveLength(2)
})
