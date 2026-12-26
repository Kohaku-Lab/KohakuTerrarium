// @vitest-environment node
import { readFileSync } from "node:fs"

import { parseAst } from "vite"
import { describe, expect, it } from "vitest"

import {
  backImport,
  elementParts,
  partFolders,
  styleImports,
  withParts,
} from "../scripts/vite-element-parts.mjs"
import { withNamedClasses } from "../scripts/vite-element-selectors.mjs"

describe("styles of Element Plus", () => {
  it("name no part of a class above other elements, which makes any change of a class dear", () => {
    const read = (path) =>
      readFileSync(new URL(`../node_modules/element-plus/${path}`, import.meta.url), "utf8")
    const all = withNamedClasses(read("dist/index.css"))
    const above = /\[class\*=[^\]]+\] [^,{]*\[class/
    expect(read("dist/index.css")).toMatch(above)
    expect(all).not.toMatch(above)
    const field = withNamedClasses(read("theme-chalk/el-input-number.css"))
    expect(field).toContain(
      ".el-input-number.el-input-number--small.is-controls-right .el-input-number__decrease",
    )
    expect(field).not.toMatch(above)
  })
})

describe("parts of Element Plus", () => {
  const folders = partFolders()
  const split = (code) => withParts(code, parseAst(code), folders)

  it("are imported from their own folders with their styles", () => {
    const out = split('import { ElSelect as Pick, ElOption } from "element-plus"\nuse(Pick)')
    expect(out).not.toMatch(/from "element-plus"/)
    expect(out).toContain(
      'import { ElSelect as Pick } from "element-plus/es/components/select/index.mjs";',
    )
    expect(out).toContain('import "element-plus/es/components/select/style/css";')
    expect(out).toMatch(/ElOption as ElOption \} from "element-plus\/es\/components\/select\//)
    expect(out).toContain("use(Pick)")
    expect(parseAst(out).body.length).toBe(5)
  })

  it("include functions, hooks and directives", () => {
    const names = ["ElMessage", "ElMessageBox", "vLoading", "localeContextKey", "useLocale"]
    for (const name of names) expect(folders[name], name).toBeTruthy()
    expect(styleImports(["ElMessageBox", "localeContextKey"])).toBe(
      'import "element-plus/es/components/message-box/style/css";',
    )
  })

  it("bring what lets Back close a dialog, a drawer or a question, also when the build names them", () => {
    const back = 'import "@/platform/navigation/dialogBack";'
    const serve = (code, id) => elementParts().transform(code, id)?.code
    for (const line of [
      'import { ElButton, ElDialog } from "element-plus"',
      "import { ElDrawer as __unplugin_components_0 } from 'element-plus/es'",
    ]) {
      expect(serve(line, "C:\\src\\components\\A.vue")).toContain(back)
      expect(serve(line, "C:\\src\\platform\\navigation\\dialogBack.js")).not.toContain(back)
    }
    expect(serve('import { ElButton } from "element-plus"', "/src/A.vue")).not.toContain(back)
    const question = 'import "@/platform/navigation/questionBack";'
    expect(backImport(["ElMessageBox"], "/src/features/A.vue")).toBe(question)
    expect(backImport(["ElMessageBox"], "/src/platform/navigation/questionBack.js")).toBe("")
  })

  it("stop the build when the library has no such part", () => {
    expect(() => split('import { ElNothing } from "element-plus"')).toThrow(/ElNothing/)
  })
})
