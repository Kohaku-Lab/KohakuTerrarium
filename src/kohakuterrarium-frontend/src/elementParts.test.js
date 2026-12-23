// @vitest-environment node
import { parseAst } from "rolldown/parseAst"
import { describe, expect, it } from "vitest"

import { partFolders, styleImports, withParts } from "../scripts/vite-element-parts.mjs"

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

  it("stop the build when the library has no such part", () => {
    expect(() => split('import { ElNothing } from "element-plus"')).toThrow(/ElNothing/)
  })

  it("leave other imports alone", () => {
    const code = 'import "element-plus/theme-chalk/dark/css-vars.css"\nimport { ref } from "vue"'
    expect(split(code)).toBe(code)
  })
})
