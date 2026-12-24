import { readFileSync } from "node:fs"
import { join } from "node:path"

import { expect, it } from "vitest"

import { SDK_EXPORT_NAMES } from "@/ext/sdk/exports"
import * as Sdk from "@/ext/sdk/mock"

const PAGE = join(process.cwd(), "../../docs/en/guides/ui-extensions.md")
const FROM_SDK = /^import \{([^}]+)\} from "@kohakuterrarium\/ui-sdk"$/gm

it("runs the JavaScript the guide on UI extensions shows", async () => {
  const page = readFileSync(PAGE, "utf-8").replaceAll("\r\n", "\n")
  const pieces = [...page.matchAll(/^```js\n([\s\S]*?)^```$/gm)].map((found) => found[1])
  const host = Sdk.createMockHost({
    block: { id: "b1", source: "{}" },
    message: { id: "m1" },
    file: { path: "a.csv" },
    node: { id: "c1" },
  })
  const setups = []
  for (const piece of pieces) {
    if (piece.startsWith("// ui/app.js")) {
      new Function(piece) // a classic script: no import and no await at its top
      continue
    }
    for (const [, names] of piece.matchAll(FROM_SDK))
      expect(SDK_EXPORT_NAMES).toEqual(expect.arrayContaining(names.trim().split(/\s*,\s*/)))
    const body = piece.replace(FROM_SDK, "").replace("export default ", "return ")
    const entry = new Function("kt", ...Object.keys(Sdk), body)(host.kt, ...Object.values(Sdk))
    if (entry) await host.register(entry)
  }
  for (const [kind, entries] of Object.entries(host.registered))
    for (const [id, { component }] of entries) {
      component.setup?.()
      setups.push(`${kind} ${id}`)
    }
  expect(setups).toHaveLength(page.match(/^ *kt\.register[A-Z]\w*\("/gm).length)
})
