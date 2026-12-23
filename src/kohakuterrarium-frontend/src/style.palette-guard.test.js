import { readdirSync, readFileSync, statSync } from "node:fs"
import { join, relative } from "node:path"

import { describe, expect, it } from "vitest"

import unoConfig from "../uno.config.js"
import { GEM_TOKENS, TERMINAL_DARK } from "./features/chat/message/gemTokens.js"

const SRC = "src"
const SKIP_DIRS = new Set(["node_modules", "locales"])
const GEM_NAMES = Object.keys(unoConfig.theme.colors).filter(
  (name) => typeof unoConfig.theme.colors[name] === "object",
)
const UTILITY = "(?:text|bg|border|ring|from|to|via|fill|stroke|divide|outline|placeholder|accent)"
const DEFAULT_PALETTE =
  "(?:red|blue|green|yellow|orange|purple|pink|indigo|violet|gray|grey|slate|zinc|stone|neutral|cyan|sky|lime|rose|fuchsia|amber|emerald|teal)"

const BANNED = [
  {
    reason: "gem colours only have light / DEFAULT / shadow shades",
    pattern: new RegExp(
      `${UTILITY}-(?:${GEM_NAMES.join("|")})-(?:dark|deep|darker)(?![\\w-])`,
      "g",
    ),
  },
  {
    reason: "colour name is not in the gem theme",
    pattern: new RegExp(`(?<![\\w-])${UTILITY}-(?:teal|emerald)(?:-[a-z]+)?(?![\\w-])`, "g"),
  },
  {
    reason: "default Tailwind palette scale instead of gem / warm colours",
    pattern: new RegExp(`(?<![\\w-])${UTILITY}-${DEFAULT_PALETTE}-\\d{2,3}\\b`, "g"),
  },
  {
    reason: "off-palette blue; the primary accent is iolite",
    pattern: /rgba?\(\s*90,\s*140,\s*200|#5a8cc8/gi,
  },
  {
    reason: "off-palette red; danger is the coral gem",
    pattern: /rgba?\(\s*231,\s*76,\s*60/g,
  },
  {
    reason: "ad-hoc warm grey; use the warm-500 theme variable",
    pattern: /rgba?\(\s*120,\s*109,\s*98/g,
  },
  {
    reason: "charts and tones take the gem tokens",
    pattern: /#(?:e8a33d|d9534f|f56c6c|409eff)\b/gi,
  },
  {
    reason: "a small dot or bar in iolite is a mark; bg-iolite is the solid under white text",
    pattern: /\b[wh]-(?:0\.5|1|1\.5|2)\s[^"\n]*\bbg-iolite(?![\w/-])/g,
  },
  {
    reason: "a dark line or word in iolite takes its token by itself",
    pattern: /dark:(?:[\w-]+:)*(?:border|ring|outline|stroke)-iolite-light/g,
  },
]
const KNOWN = new Set(
  [
    ...Object.values(unoConfig.theme.colors).flatMap((c) =>
      typeof c === "object" ? Object.values(c) : c,
    ),
    ...Object.values(GEM_TOKENS.light),
    ...Object.values(GEM_TOKENS.dark),
    ...Object.values(TERMINAL_DARK),
  ].map((color) => color.toLowerCase()),
)
const COLOR = /#([0-9a-f]{6})\b|rgba?\(\s*(\d+)[ ,]+(\d+)[ ,]+(\d+)/gi

/** The colour of a match when it is neither warm stone nor a gem, else "". */
function strangeColor([, hex, ...parts]) {
  const [r, g, b] = hex
    ? [0, 2, 4].map((at) => parseInt(hex.slice(at, at + 2), 16))
    : parts.map(Number)
  const name = `#${[r, g, b].map((c) => c.toString(16).padStart(2, "0")).join("")}`
  const warm = b <= r + 2 && g <= r + 8 && Math.max(r, g, b) - Math.min(r, g, b) <= 70
  return warm || KNOWN.has(name) ? "" : name
}

// Files that may name colours outside the gem theme, with the reason.
const ALLOWED = new Map([
  [
    "features/attention/store/useAttentionEffects.js",
    "favicon SVG data URLs cannot use utility classes",
  ],
])

function sourceFiles(dir) {
  const found = []
  for (const name of readdirSync(dir)) {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) {
      if (!SKIP_DIRS.has(name)) found.push(...sourceFiles(path))
    } else if (/\.(vue|js|css)$/.test(name) && !/\.test\.js$/.test(name)) {
      found.push(path)
    }
  }
  return found
}

describe("palette guard", () => {
  it("uses only gem and warm colours in application source", () => {
    const offenders = []
    for (const file of sourceFiles(SRC)) {
      const name = relative(SRC, file).replaceAll("\\", "/")
      if (ALLOWED.has(name)) continue
      const text = readFileSync(file, "utf8")
      for (const { pattern, reason } of BANNED) {
        for (const match of text.matchAll(pattern)) {
          const line = text.slice(0, match.index).split("\n").length
          offenders.push(`${name}:${line} ${match[0]} (${reason})`)
        }
      }
      for (const match of text.matchAll(COLOR)) {
        const color = strangeColor(match)
        const line = text.slice(0, match.index).split("\n").length
        if (color) offenders.push(`${name}:${line} ${color} (use a token of gemTokens.js)`)
      }
    }
    expect(offenders).toEqual([])
  })

  it("knows a blue surface or a strange purple from stone and gems", () => {
    const strange = (text) => [...text.matchAll(COLOR)].map(strangeColor).filter(Boolean)
    const old =
      "#1a1a2e #0d0d1a #9d94e8 #8b7bb5 #b9aef2 #6366f1 #5b8def #4cb782 rgba(157, 148, 232, 0.1)"
    expect(strange(old)).toHaveLength(9)
    expect(strange("#1a1816 #F1EDE7 #9d94f0 rgba(90, 79, 207, 0.4) rgb(0 0 0 / 0.1)")).toEqual([])
  })

  it("shows done in sage, and work in progress in amber", () => {
    const read = (name) => readFileSync(join(SRC, name), "utf8")
    expect(read("design/StatusDot.vue")).toMatch(/case "done":\s+return "bg-sage"/)
    expect(read("design/format/colors.js")).toMatch(/case "done":\s+return GEM\.sage/)
    expect(read("features/chat/message/row/conversation-message.css")).toContain(
      "--kt-conversation-success: var(--kg-ink-sage)",
    )
    expect(read("style.css")).toContain("--el-color-success: var(--kg-mark-sage)")
    const line = read("features/chat/message/row/chat-transcript-section.css")
    expect(line).toMatch(
      /\.kt-transcript-processing \{[^}]*--kt-color-amber[^}]*color: var\(--kt-attention\)/,
    )
    expect(read("features/chat/message/row/conversation-message.css")).toMatch(
      /--kt-conversation-attention: var\(--kt-color-amber/,
    )
  })

  it("defines every btn-* shortcut the source uses", () => {
    const defined = new Set(Object.keys(unoConfig.shortcuts))
    const missing = []
    for (const file of sourceFiles(SRC)) {
      const text = readFileSync(file, "utf8")
      for (const match of text.matchAll(/(?<![\w:-])btn-[a-z][a-z-]*(?![\w-])/g)) {
        if (!defined.has(match[0])) missing.push(`${relative(SRC, file)} ${match[0]}`)
      }
    }
    expect(missing).toEqual([])
  })

  it("keeps every allowlist entry pointing at a real file", () => {
    for (const name of ALLOWED.keys()) {
      expect(() => statSync(join(SRC, name))).not.toThrow()
    }
  })
})

describe("Element Plus colours", () => {
  it.each(["primary", "success", "warning", "danger", "error"])("%s is a gem", (name) => {
    const css = readFileSync("src/style.css", "utf8")
    expect(css).toMatch(new RegExp(`--el-color-${name}: var\\(--kg-mark-\\w+\\);`))
  })
})
