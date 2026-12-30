import { defineConfig, presetWind, presetIcons, transformerDirectives } from "unocss"

import { gemTokensCss } from "./src/features/markdown/code/gemTokens.js"

// Iolite on the page is a token, since it differs between light and dark: words take the
// ink, lines and focus rings the mark. `bg-iolite` stays the solid of a filled button.
const token = (name, percent) =>
  percent ? `color-mix(in srgb, var(--kg-${name}) ${percent}%, transparent)` : `var(--kg-${name})`
const LINES = {
  border: "border-color",
  "border-t": "border-top-color",
  "border-r": "border-right-color",
  "border-b": "border-bottom-color",
  "border-l": "border-left-color",
  outline: "outline-color",
  ring: "--un-ring-color",
  stroke: "stroke",
  fill: "fill",
  accent: "accent-color",
}

// Gems as words: ink on a light page, the gem itself on a dark one and on an icon.
const WORD_INK = {
  amber: "amber",
  "amber-shadow": "amber",
  aquamarine: "aquamarine",
  sage: "sage",
  coral: "coral",
  taaffeite: "taaffeite",
}
const WORDS = Object.keys(WORD_INK)
const words = (value) => WORDS.map((name) => `--kt-word-${name}: ${value(name)};`).join(" ")

// The text of the page by role (`--kt-fs-*` in style.css) and the height of its lines.
const TEXT = {
  micro: 1.35,
  caption: 1.45,
  code: 1.5,
  body: 1.5,
  emphasis: 1.5,
  title: 1.4,
  h2: 1.35,
  h1: 1.3,
}

// `narrow:` and `tight:` are a phone, or a page in a pane of little width: the nearest
// element with `kt-pane` tells the width.
const ROOM = { narrow: "48rem", tight: "40rem" }
const roomVariant = {
  name: "kt-room",
  match(matcher) {
    const [, name, rest] = matcher.match(/^(narrow|tight):(.+)$/) || []
    if (!name) return matcher
    const within = (parent, parentOrder) => ({
      matcher: rest,
      handle: (input, next) =>
        next({
          ...input,
          parent: `${input.parent ? `${input.parent} $$ ` : ""}${parent}`,
          parentOrder,
        }),
    })
    const order = name === "tight" ? 2 : 1
    return [
      within("@media (max-width: 767.9px)", 3000 + order),
      within(`@container pane (max-width: ${ROOM[name]})`, 3010 + order),
    ]
  },
}

// What a finger touched last stays under `:hover`. There a `hover:` class holds only while the
// finger presses (`src/platform/device/fingerPoints.js`). The last part of a selector is meant:
// `group-hover:` stays, since it brings out what a row has.
const HOVER = /(?<!\\):hover(?![^\s>+~]*[\s>+~])/g
const byPointer = (util) => {
  util.selector = util.selector.replace(HOVER, ":hover:where(:active, html:not([data-finger]) *)")
}

export default defineConfig({
  layers: { text: -2 },
  postprocess: [byPointer],
  // Extensions use them too.
  safelist: Object.keys(TEXT).map((role) => `kt-text-${role}`),
  // Class names also live in .js modules (icon and accent tables), not only in templates.
  // Only such modules are listed: in other code an attribute like font-size="11" reads as a class.
  content: {
    pipeline: {
      include: [
        /\.(vue|svelte|[jt]sx|mdx?|astro|html)($|\?)/,
        /[\\/]src[\\/](design|features|state)[\\/](?!.*[\\/]store[\\/]).*(?<!\.test)\.js($|\?)/,
        /[\\/]src[\\/](ext[\\/](host|kinds|overlay)[\\/]([\w-]+[\\/])*\w+|features[\\/]drives[\\/]store[\\/]driveStatus)\.js($|\?)/,
      ],
    },
  },
  presets: [
    presetWind(),
    presetIcons({
      scale: 1.2,
      extraProperties: {
        display: "inline-block",
        "vertical-align": "middle",
      },
    }),
  ],
  transformers: [transformerDirectives()],
  preflights: [
    {
      getCSS: ({ theme }) => {
        const declarations = []
        for (const [name, value] of Object.entries(theme.colors)) {
          if (typeof value === "string") {
            declarations.push(`--kt-color-${name}: ${value};`)
            continue
          }
          for (const [shade, hex] of Object.entries(value)) {
            const suffix = shade === "DEFAULT" ? "" : `-${shade}`
            declarations.push(`--kt-color-${name}${suffix}: ${hex};`)
          }
        }
        const quiet = ":root {\n  --kt-color-warm-500: var(--kg-muted);\n}"
        const inks = `:root { ${words((name) => `var(--kg-ink-${WORD_INK[name]})`)} }`
        const gems = `html.dark, [class*="i-carbon-"] { ${words((name) => `var(--kt-color-${name})`)} }`
        return `:root {\n  ${declarations.join("\n  ")}\n}\n${gemTokensCss()}\n${quiet}\n${inks}\n${gems}`
      },
    },
  ],
  variants: [roomVariant],
  rules: [
    ["kt-pane", { container: "pane / inline-size" }],
    [
      new RegExp(`^kt-text-(${Object.keys(TEXT).join("|")})$`),
      ([, role]) => ({ "font-size": `var(--kt-fs-${role})`, "line-height": TEXT[role] }),
      { layer: "text" },
    ],
    [/^text-iolite(?:\/(\d+))?$/, ([, percent]) => ({ color: token("ink-iolite", percent) })],
    [
      /^(border(?:-[trbl])?|outline|ring|stroke|fill|accent)-iolite(?:\/(\d+))?$/,
      ([, line, percent]) => ({ [LINES[line]]: token("mark-iolite", percent) }),
    ],
    // Words of a written size grow with the reading size too, and none is smaller than 11px.
    [
      /^text-\[([\d.]+)px\]$/,
      ([, px]) => ({
        "font-size": `max(${px}px, ${px} * var(--kt-word-px, 0.0625rem), var(--kt-word-least, 11px))`,
      }),
    ],
    // The quiet grey of words is a token; lines and fills keep the stone.
    [/^text-warm-500$/, () => ({ color: "var(--kt-color-warm-500)" })],
    ["fill-warm-500", { fill: "var(--kt-color-warm-500)" }],
    [
      new RegExp(`^text-(${WORDS.join("|")})/(\\d+)$`),
      ([, name, percent]) => ({
        color: `color-mix(in srgb, var(--kt-word-${name}) ${percent}%, transparent)`,
      }),
    ],
    [/^text-sage-ink$/, () => ({ color: token("ink-sage") })],
    ["bg-iolite-mark", { "background-color": token("mark-iolite") }],
  ],
  theme: {
    textColor: Object.fromEntries(WORDS.map((name) => [name, `var(--kt-word-${name})`])),
    colors: {
      // Gem accent colors
      sapphire: {
        light: "#D6E3F8",
        DEFAULT: "#0F52BA",
        shadow: "#082567",
      },
      aquamarine: {
        light: "#D4EDE8",
        DEFAULT: "#4C9989",
        shadow: "#1B6B5A",
      },
      taaffeite: {
        light: "#E8D5ED",
        DEFAULT: "#A57EAE",
        shadow: "#6B4670",
      },
      iolite: {
        light: "#DDD0F0",
        DEFAULT: "#5A4FCF",
        shadow: "#312A7A",
      },
      amber: {
        light: "#F5E6C8",
        DEFAULT: "#D4920A",
        shadow: "#8B5E00",
      },
      // Functional
      coral: {
        light: "#F5D5D5",
        DEFAULT: "#D46B6B",
        shadow: "#8B3A3A",
      },
      sage: {
        light: "#D5E8DA",
        DEFAULT: "#5A9E6F",
        shadow: "#3A6B48",
      },
      // Surface (light mode)
      warm: {
        50: "#F7F5F2",
        100: "#EFECE7",
        200: "#E0DBD4",
        300: "#C5BFB7",
        400: "#A09A92",
        500: "#8A8480",
        600: "#6A645F",
        700: "#4A4540",
        800: "#3A3632",
        900: "#2A2724",
        950: "#1A1816",
      },
    },
  },
  shortcuts: {
    "nav-rail":
      "w-14 flex flex-col items-center py-3 gap-1 border-r border-warm-200 dark:border-warm-700 bg-warm-100 dark:bg-warm-950",
    "nav-item":
      "w-10 h-10 flex items-center justify-center rounded-lg cursor-pointer bg-transparent text-warm-600 dark:text-warm-400 hover:bg-warm-200/60 dark:hover:bg-warm-700/40 transition-colors",
    "nav-item-active":
      "nav-item !bg-warm-200/80 dark:!bg-warm-800/60 !text-iolite dark:!text-iolite-light",
    card: "bg-white dark:bg-warm-900 rounded-xl border border-warm-200/60 dark:border-warm-700/60",
    "card-hover":
      "card hover:border-warm-300/80 dark:hover:border-warm-600/60 hover:shadow-sm transition-all cursor-pointer",
    "user-message": "px-3.5 pt-2 pb-3 rounded-xl bg-warm-100 dark:bg-warm-800",
    "btn-primary":
      "px-4 py-2 rounded-lg bg-iolite text-white hover:bg-iolite-shadow transition-colors font-medium kt-text-body border-none",
    "btn-secondary":
      "px-4 py-2 rounded-lg bg-warm-100 dark:bg-warm-800 text-warm-700 dark:text-warm-300 hover:bg-warm-200 dark:hover:bg-warm-700 transition-colors font-medium kt-text-body border border-warm-300/60 dark:border-warm-700/50",
    "btn-ghost":
      "px-2.5 py-1 rounded-lg kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-700/40 transition-colors disabled:opacity-50 disabled:cursor-not-allowed",
    "btn-icon":
      "inline-flex items-center justify-center w-8 h-8 rounded-lg text-warm-600 dark:text-warm-400 hover:bg-warm-200/60 hover:text-warm-700 dark:hover:bg-warm-700/40 dark:hover:text-warm-200 transition-colors disabled:opacity-50 disabled:cursor-not-allowed",
    // Drawn 1 px over the line it stands on, without moving what is beside it.
    "round-left": "relative -left-px",
    "round-right": "relative left-px",
    // An icon that points to the right, alone in its button.
    "points-right": "translate-x-px",
    "gem-badge": "inline-flex items-center px-2 py-0.5 rounded-full kt-text-caption font-medium",
    chip: "inline-flex items-center px-2 h-6 rounded-full kt-text-caption leading-none border border-solid transition-colors cursor-pointer",
    "chip-warm":
      "inline-flex items-center px-1.5 py-0.5 rounded-full kt-text-caption leading-none border border-solid border-warm-200 dark:border-warm-700 bg-warm-100 dark:bg-warm-800 text-warm-600 dark:text-warm-300",
    "chip-iolite":
      "inline-flex items-center px-1.5 py-0.5 rounded-full kt-text-caption leading-none border border-solid border-iolite/40 bg-iolite/10 text-iolite dark:text-iolite-light",
    "chip-aqua":
      "inline-flex items-center px-1.5 py-0.5 rounded-full kt-text-caption leading-none border border-solid border-aquamarine/40 bg-aquamarine/10 text-aquamarine-shadow dark:text-aquamarine-light",
    "chip-amber":
      "inline-flex items-center px-1.5 py-0.5 rounded-full kt-text-caption leading-none border border-solid border-amber/40 bg-amber/10 text-amber-shadow dark:text-amber-light",
    "container-page": "max-w-6xl mx-auto px-4 sm:px-6 py-4 sm:py-6",
    "section-title": "kt-text-title font-semibold text-warm-800 dark:text-warm-200 mb-4",
    "text-body": "kt-text-body text-warm-800 dark:text-warm-200",
    "text-secondary": "kt-text-body text-warm-600 dark:text-warm-400",
    "input-field":
      "w-full px-3 py-2 rounded-lg bg-[var(--color-bg)] dark:bg-warm-900 border border-warm-200 dark:border-warm-700 text-warm-800 dark:text-warm-200 placeholder:text-warm-500 focus:outline-none focus:border-iolite dark:focus:border-iolite-light transition-colors kt-text-body",
  },
})
