// @vitest-environment node
import { describe, expect, it } from "vitest"

import { findLocalPaths, parseLocalPath } from "./localPaths.js"

const prose = (text) =>
  findLocalPaths(text).map((p) => {
    expect(text.slice(p.start, p.end).startsWith(p.path)).toBe(true)
    return p.path + (p.line ? `:${p.line}` : "") + (p.endLine ? `-${p.endLine}` : "")
  })

describe("paths in prose", () => {
  it.each([
    ["The refill is in src/limiter/bucket.py:14, see it.", ["src/limiter/bucket.py:14"]],
    ["Lines src/a.py:10-20 and src/b.ts:7:3.", ["src/a.py:10-20", "src/b.ts:7"]],
    ["src/a.py#L10-L20 too", ["src/a.py:10-20"]],
    ["README.md explains it; main.py runs it.", ["README.md", "main.py"]],
    ["Edit ./x.yaml, ../lib/y.rs and ~/z.toml", ["./x.yaml", "../lib/y.rs", "~/z.toml"]],
    ["Open C:\\work\\app\\main.py:3 now", ["C:\\work\\app\\main.py:3"]],
    ["Open C:/work/app/main.py now", ["C:/work/app/main.py"]],
    ["at /home/me/app/main.go.", ["/home/me/app/main.go"]],
    ["請看docs/報告/說明.md。", ["docs/報告/說明.md"]],
    ["請看 報告/說明.md，謝謝", ["報告/說明.md"]],
    ["在src/a.py:10行和src/b.py裡", ["src/a.py:10", "src/b.py"]],
    ["寫進 清單.md，寫好了：待辦.txt", ["清單.md", "待辦.txt"]],
    ["看.gitignore，再把清單.md給我", [".gitignore"]],
    ["報告/說明.md", ["報告/說明.md"]],
    ['the file "docs/my report.md" is new', ["docs/my report.md"]],
    ["the file “docs/my report.md:4” is new", ["docs/my report.md:4"]],
    ["the Makefile:12 rule", ["Makefile:12"]],
    ["(src/a.py)", ["src/a.py"]],
  ])("finds %s", (text, expected) => {
    expect(prose(text)).toEqual(expected)
  })

  it.each([
    "and/or, TCP/IP, 1/2, 12/25/2026, v1.2.3, 3.14",
    "https://example.com/a/b.py and http://localhost:8001/x/y.html",
    "example.com/a/b.py, docs.python.org/3/library/os.html",
    "Use Node.js, Vue.js or React/Vue.js with application/json",
    "mail me@site.md or git@github.com:org/repo.py",
    "a class Foo.h or obj.c in passing",
    "import x from @scope/pkg/index.js",
    "src/.../deep.py and src/*.py and ${HOME}/x.py",
    "請看說明.md",
    "app/[id]/page.tsx and src/*_test.py and <id>/x.py",
    "file://host/share/x.py",
    "C:\\Users\\me\\My Docs\\a.py",
    "either main.py/test.py",
    "e.g. this, i.e. that... and so on/etc.",
  ])("leaves %s alone", (text) => {
    expect(prose(text)).toEqual([])
  })

  it("finds the address of a file, whole", () => {
    const text = "Open file:///D:/my%20films/index.html or file:///home/me/a.mp4."
    const found = findLocalPaths(text)
    expect(found.map(({ path }) => path)).toEqual(["D:/my films/index.html", "/home/me/a.mp4"])
    expect(text.slice(found[0].start, found[0].end)).toBe("file:///D:/my%20films/index.html")
  })

  it("stays fast on hostile input", () => {
    const started = performance.now()
    for (const piece of ["a.py中", "中", "../", "a.", "\\", ":1", '"a/b '])
      findLocalPaths(piece.repeat(20000))
    expect(performance.now() - started).toBeLessThan(1500)
  })
})

describe("paths in inline code and link targets", () => {
  it.each([
    ["src/my file.py", "src/my file.py", null],
    ["報告 v2.docx", "報告 v2.docx", null],
    ["app/[id]/page.tsx:3", "app/[id]/page.tsx", 3],
    ["src/a.py(12)", "src/a.py", 12],
    ["vue.config.js", "vue.config.js", null],
    [".gitignore", ".gitignore", null],
    ["D:\\x y\\b.csv", "D:\\x y\\b.csv", null],
  ])("reads %s", (text, path, line) => {
    expect(parseLocalPath(text)).toMatchObject({ path, line })
  })

  it.each([
    "python src/a.py",
    "npm run build.js",
    "cat a.py b.py",
    "a.py b.py",
    "black --check src/x.py",
    "self.h",
    "console.log",
    "response.json",
    "process.env",
    "os.path",
    "src/",
    "/api/files.json",
    "\\\\server\\share\\a.png",
    "//server/share/a.png",
    "javascript:alert(1)//a.py",
    "data:text/html,x.html",
    "https://x.test/a.py",
    "x\u0000.py",
    "a|b.py",
    "",
    "x".repeat(500) + ".py",
  ])("refuses %s", (text) => {
    expect(parseLocalPath(text)).toBe(null)
  })
})
