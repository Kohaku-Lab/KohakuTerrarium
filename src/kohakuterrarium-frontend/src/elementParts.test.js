// @vitest-environment node
import { parseAst } from "rolldown/parseAst"
import { describe, expect, it } from "vitest"

import {
  backImport,
  elementParts,
  partFolders,
  styleImports,
  withParts,
} from "../scripts/vite-element-parts.mjs"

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

  it("bring what lets Back close a dialog or drawer, also when the build names them", () => {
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
    expect(backImport(["ElMessageBox"])).toBe("")
  })

  it("stop the build when the library has no such part", () => {
    expect(() => split('import { ElNothing } from "element-plus"')).toThrow(/ElNothing/)
  })

  it("leave other imports alone", () => {
    const code = 'import "element-plus/theme-chalk/dark/css-vars.css"\nimport { ref } from "vue"'
    expect(split(code)).toBe(code)
  })
})
