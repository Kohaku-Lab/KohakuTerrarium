// The website and the docs as one build. The docs' own settings are
// ../docs/docs.config.js; this file adds the pages around them, the menu, the
// name and a sidebar in groups.

import { existsSync } from "node:fs"
import docs from "../docs/docs.config.js"
import { candidate, line, soon } from "./src/coming.mjs"
import { FRAMEWORK, menu, news, NEWS, SOURCE } from "./src/menu.mjs"
import { plain, wordsFor } from "./src/words/index.mjs"

// ---------------------------------------------------------------------------
// Sidebar: one tree for every locale. A group is [label key, ...entries]; a
// page is its path; a page with its own label is { file, label }.
// ---------------------------------------------------------------------------

const labels = {
  overview: ["Overview", "總覽", "总览"],
  tutorials: ["Tutorials", "教學", "教程"],
  guides: ["Guides", "使用指南", "使用指南"],
  start: ["First steps", "起步", "起步"],
  creatures: ["Build a creature", "做一隻生物", "做一只生物"],
  teams: ["Teams and long tasks", "團隊與長期任務", "团队与长期任务"],
  python: ["From Python", "用 Python", "用 Python"],
  screens: ["Terminal, web and app", "終端機、網頁與桌面", "终端、网页与桌面"],
  serve: ["Run it on a server", "放在伺服器上", "放在服务器上"],
  concepts: ["Concepts", "核心概念", "核心概念"],
  foundations: ["Foundations", "基礎", "基础"],
  modules: ["Modules", "模組", "模块"],
  multiAgent: ["Multi-agent", "多代理系統", "多智能体系统"],
  pythonNative: ["Python-native", "Python 原生整合", "Python 原生整合"],
  implNotes: ["Implementation notes", "實作筆記", "实现笔记"],
  reference: ["Reference", "參考", "参考"],
  development: ["Development", "開發", "开发"],
}

const overview = (file) => ({ file, label: "overview" })

const pages = [
  ["overview", "README.md"],
  [
    "tutorials",
    overview("tutorials/README.md"),
    "tutorials/start-here.md",
    "tutorials/creature-from-scratch.md",
    "tutorials/thinking-in-modules.md",
    "tutorials/first-trigger.md",
    "tutorials/first-creature.md",
    "tutorials/first-custom-tool.md",
    "tutorials/first-plugin.md",
    "tutorials/first-package.md",
    "tutorials/first-package-in-studio.md",
    "tutorials/sharing-a-package.md",
    "tutorials/first-terrarium.md",
    "tutorials/first-python-embedding.md",
    "tutorials/locking-down-your-host.md",
  ],
  [
    "guides",
    overview("guides/README.md"),
    [
      "start",
      "guides/getting-started.md",
      "guides/from-2-to-3.md",
      "guides/settings.md",
      "guides/models-and-keys.md",
      "guides/asking-before-changes.md",
      "guides/cost.md",
      "guides/configuration.md",
      "guides/sessions.md",
      "guides/back-up-and-move.md",
      "guides/cli-and-ui-equivalents.md",
      "guides/examples.md",
    ],
    [
      "creatures",
      "guides/raising-creatures.md",
      "guides/creatures.md",
      "guides/become-two.md",
      "guides/custom-modules.md",
      "guides/plugins.md",
      "guides/sub-agents.md",
      "guides/history-search.md",
      "guides/browser.md",
      "guides/computer-use.md",
      "guides/mcp.md",
      "guides/mcp-server.md",
      "guides/connect-agents.md",
      "guides/external-creatures.md",
      "guides/symbionts.md",
      "guides/gems.md",
      "guides/packages.md",
    ],
    [
      "teams",
      "guides/terrariums.md",
      "guides/goal.md",
      "guides/programmatic-drive.md",
      "guides/drive-identity-recovery.md",
    ],
    [
      "python",
      "guides/programmatic-usage.md",
      "guides/composition.md",
      "guides/studio.md",
    ],
    [
      "screens",
      "guides/ktui.md",
      "guides/terminal-commands.md",
      "guides/scripts.md",
      "guides/cli-multi-creature.md",
      "guides/frontend-layout.md",
      "guides/split-tabs.md",
      "guides/multi-chat.md",
      "guides/giving-files.md",
      "guides/voice.md",
      "guides/give-a-copy.md",
      "guides/stickers.md",
      "guides/canvas.md",
      "guides/proposals.md",
      "guides/web-chat-slash-commands.md",
      "guides/chat-widgets.md",
      "guides/ui-extensions.md",
      "guides/desktop-app.md",
      "guides/vscode.md",
      "guides/package-managers.md",
      "guides/company-networks.md",
      "guides/downloads.md",
      "guides/app-update.md",
    ],
    [
      "serve",
      "guides/serving.md",
      "guides/use-from-outside.md",
      "guides/authentication.md",
      "guides/laboratory.md",
      "guides/work-elsewhere.md",
      "guides/deployment-docker.md",
      "guides/deployment-systemd.md",
      "guides/deployment-reverse-proxy.md",
    ],
  ],
  [
    "concepts",
    overview("concepts/README.md"),
    [
      "foundations",
      overview("concepts/foundations/README.md"),
      "concepts/foundations/why-kohakuterrarium.md",
      "concepts/foundations/what-is-an-agent.md",
      "concepts/foundations/composing-an-agent.md",
    ],
    [
      "modules",
      overview("concepts/modules/README.md"),
      "concepts/modules/controller.md",
      "concepts/modules/input.md",
      "concepts/modules/trigger.md",
      "concepts/modules/tool.md",
      "concepts/modules/sub-agent.md",
      "concepts/modules/output.md",
      "concepts/modules/channel.md",
      "concepts/modules/session-and-environment.md",
      "concepts/modules/history-and-compaction.md",
      "concepts/modules/plugin.md",
    ],
    [
      "multiAgent",
      overview("concepts/multi-agent/README.md"),
      "concepts/multi-agent/terrarium.md",
      "concepts/multi-agent/privileged-node.md",
      "concepts/multi-agent/dynamic-graph.md",
      "concepts/multi-agent/drive.md",
      "concepts/studio.md",
      "concepts/laboratory.md",
    ],
    [
      "pythonNative",
      overview("concepts/python-native/README.md"),
      "concepts/python-native/agent-as-python-object.md",
      "concepts/python-native/composition-algebra.md",
    ],
    "concepts/patterns.md",
    "concepts/boundaries.md",
    "concepts/glossary.md",
    [
      "implNotes",
      overview("concepts/impl-notes/README.md"),
      "concepts/impl-notes/prompt-aggregation.md",
      "concepts/impl-notes/stream-parser.md",
      "concepts/impl-notes/non-blocking-compaction.md",
      "concepts/impl-notes/session-persistence.md",
      "concepts/impl-notes/graph-and-sessions.md",
      "concepts/impl-notes/bounded-shutdown.md",
    ],
  ],
  [
    "reference",
    overview("reference/README.md"),
    "reference/cli.md",
    "reference/configuration.md",
    "reference/builtins.md",
    "reference/builtin-plugins.md",
    "reference/python.md",
    "reference/plugin-hooks.md",
    "reference/http.md",
    "reference/http-routes.md",
    "reference/module-layout-3.0.md",
    "reference/module-layout-2.2.md",
    "reference/release-notes-1.3.0.md",
  ],
  [
    "development",
    overview("dev/README.md"),
    "dev/internals.md",
    "dev/dependency-graph.md",
    "dev/frontend.md",
    "dev/hypha.md",
    "dev/languages.md",
    "dev/what-waits.md",
    "dev/testing.md",
  ],
]

/** The tree in one language, without the pages that have no file in it. */
function sidebar(locale) {
  const at = ["en", "zh-TW", "zh-CN"].indexOf(locale)
  const text = (key) => labels[key][at]
  const read = (entry) => {
    if (Array.isArray(entry)) {
      const [key, ...children] = entry
      return { text: text(key), items: children.map(read).filter(Boolean) }
    }
    const file = entry.file || entry
    if (locale !== "en" && !existsSync(new URL(`../docs/${locale}/${file}`, import.meta.url))) return null
    return entry.label ? { file, text: text(entry.label) } : file
  }
  return pages.map(read)
}

/** The links beside the name, the same on the website and in the docs. */
function nav(locale) {
  const t = wordsFor(locale)
  return [
    ...menu(locale).map(({ name, page, href }) => ({ text: t(name), href, current: page === "/docs" })),
    { text: "GitHub", href: SOURCE },
  ]
}

/** The current terminal installers, of a candidate while there is one; handed on by this site itself (`functions/get/`). */
const installers = `/get/releases/${candidate ? "beta" : "stable"}`

const brand = {
  title: "KohakuTerrarium",
  wordmark: [
    { text: "Kohaku", tone: "amber" },
    { text: "Terrarium", tone: "iolite" },
  ],
  homeUrl: "/{locale}",
  favicon: "./src/assets/favicon.png",
  logo: "./src/assets/logo.webp",
}

function around(locale, settings) {
  return {
    ...settings,
    site: {
      ...settings.site,
      ...brand,
      description: plain(wordsFor(locale)("home.lead")),
      image: `./src/assets/cards/home-${locale}.png`,
      nav: nav(locale),
      notice: soon ? line(locale) : undefined,
    },
    sidebar: sidebar(locale),
  }
}

/** Pages of the docs that have a new address. */
const moved = [
  ["guides/memory", "guides/history-search"],
  ["guides/antigravity", "guides/external-creatures"],
  ["guides/coming-from-claude-code-or-codex", "guides/connect-agents"],
  ["concepts/modules/memory-and-compaction", "concepts/modules/history-and-compaction"],
  ["concepts/multi-agent/root-agent", "concepts/multi-agent/privileged-node"],
  ["concepts/impl-notes/compact-tail-prefix", "concepts/impl-notes/non-blocking-compaction"],
  ["concepts/impl-notes/history-mutation-source", "concepts/impl-notes/session-persistence"],
  ["reference/session-format-bridge", "concepts/impl-notes/session-persistence"],
  ["reference/drive-session-upgrade", "guides/drive-identity-recovery"],
  ["development/*", "dev"],
  ["dev/research/*", "dev"],
  ["dev/tauri-source-development", "dev"],
]

export default {
  ...docs,
  docsDir: "../docs",
  projectRoot: "../docs",
  pages: "./src/pages.mjs",
  redirects: [
    ["/install.sh", `${installers}/install.sh`],
    ["/install.ps1", `${installers}/install.ps1`],
    ["/download", "/en/download"],
    ["/examples", "/en/examples"],
    ["/whats-new", `/en${NEWS.page}`],
    [NEWS.page, `/en${NEWS.page}`],
    ...Object.keys(docs.locales).map((locale) => [`/${locale}/whats-new`, news(locale).href]),
    ...Object.keys(docs.locales).map((locale) => [`/${locale}/build`, FRAMEWORK.replace("{locale}", locale)]),
    ...docs.redirects,
    ...Object.keys(docs.locales)
      .filter((locale) => news(locale).other)
      .map((locale) => [`/${locale}${NEWS.page}`, news(locale).href]),
    ...Object.keys(docs.locales).flatMap((locale) =>
      moved.map(([from, to]) => [`/${locale}/docs/${from}`, `/${locale}/docs/${to}`]),
    ),
  ],
  url: "https://terrarium.kohaku-lab.org",
  locales: Object.fromEntries(
    Object.entries(docs.locales).map(([locale, settings]) => [locale, around(locale, settings)]),
  ),
}
