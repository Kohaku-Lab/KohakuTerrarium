import { expect, it } from "vitest"

import { listText } from "./listText"

it("joins names the way each language does", () => {
  expect(listText(["scout"], "en")).toBe("scout")
  expect(listText(["scout", "#findings"], "en")).toBe("scout and #findings")
  expect(listText(["ann", "scout", "#findings"], "zh-TW")).toBe("ann、scout 和 #findings")
  expect(listText(["ann", "scout"], "de")).toBe("ann und scout")
})
