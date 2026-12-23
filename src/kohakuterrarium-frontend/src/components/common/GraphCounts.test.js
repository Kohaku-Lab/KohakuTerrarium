import { mount } from "@vue/test-utils"
import { expect, it } from "vitest"

import GraphCounts from "./GraphCounts.vue"

const shown = (instance) => mount(GraphCounts, { props: { instance } })

it("shows only the number of creatures until the rest is known", () => {
  const listed = shown({ creatures: [], creature_count: 4, channels: [] })
  expect(listed.text()).toBe("4")
  expect(listed.attributes("title")).toBe("4 creatures")

  const known = shown({
    creatures: [{ name: "a", listen_channels: ["x"], send_channels: [] }],
    creature_count: 1,
    channels: [{ name: "x" }],
  })
  expect(known.attributes("title")).toBe("1 creature · 1 channel · 1 wire")
})
