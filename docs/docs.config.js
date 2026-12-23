/**
 * KohakuTerrarium docs site configuration.
 *
 * Multi-locale: each locale has its own sidebar and landing-page copy,
 * but the physical Markdown files live under `docs/<locale>/` and can
 * be a subset. The site build stops on a listed page that has no file,
 * so each locale's sidebar lists only the pages that locale has.
 */

import { existsSync } from "node:fs"

// ---------------------------------------------------------------------------
// Sidebar: one tree for every locale. A group is [label key, ...entries]; a
// page is its path; a page with its own label is { file, label }.
// ---------------------------------------------------------------------------

const labels = {
  overview: ["Overview", "總覽", "总览"],
  tutorials: ["Tutorials", "教學", "教程"],
  guides: ["Guides", "使用指南", "使用指南"],
  start: ["First steps", "起步", "起步"],
  creatures: ["Build a creature", "做一隻生物", "做一个智能体"],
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
    "tutorials/first-creature.md",
    "tutorials/first-custom-tool.md",
    "tutorials/first-plugin.md",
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
      "guides/configuration.md",
      "guides/sessions.md",
      "guides/cli-and-ui-equivalents.md",
      "guides/examples.md",
    ],
    [
      "creatures",
      "guides/creatures.md",
      "guides/custom-modules.md",
      "guides/plugins.md",
      "guides/sub-agents.md",
      "guides/memory.md",
      "guides/browser.md",
      "guides/mcp.md",
      "guides/mcp-server.md",
      "guides/external-creatures.md",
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
      "guides/terminal-commands.md",
      "guides/cli-multi-creature.md",
      "guides/frontend-layout.md",
      "guides/split-tabs.md",
      "guides/multi-chat.md",
      "guides/web-chat-slash-commands.md",
      "guides/chat-widgets.md",
      "guides/ui-extensions.md",
      "guides/desktop-app.md",
      "guides/app-update.md",
    ],
    [
      "serve",
      "guides/serving.md",
      "guides/authentication.md",
      "guides/laboratory.md",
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
      "concepts/modules/memory-and-compaction.md",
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
    "reference/module-layout-2.2.md",
    "reference/release-notes-1.3.0.md",
  ],
  [
    "development",
    overview("dev/README.md"),
    "dev/internals.md",
    "dev/dependency-graph.md",
    "dev/frontend.md",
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
    if (locale !== "en" && !existsSync(new URL(`./${locale}/${file}`, import.meta.url))) return null
    return entry.label ? { file, text: text(entry.label) } : file
  }
  return pages.map(read)
}

/** The links beside the name, the same as on the website. */
function siteNav(shelf, build, download, docs) {
  return [
    { text: shelf, href: "/{locale}#shelf" },
    { text: build, href: "/{locale}/build" },
    { text: download, href: "/{locale}/download" },
    { text: docs, to: "/docs", current: true },
    { text: "GitHub", href: "https://github.com/Kohaku-Lab/KohakuTerrarium" },
  ]
}

/** The release that always holds the current terminal installers. */
const installers = "https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable"

const brand = {
  title: "KohakuTerrarium",
  wordmark: [
    { text: "Kohaku", tone: "amber" },
    { text: "Terrarium", tone: "iolite" },
  ],
  homeUrl: "/{locale}",
  favicon: "./docs-assets/favicon.png",
  logo: "./docs-assets/logo.webp",
}

// ---------------------------------------------------------------------------
// Home-page cards (shared layout, per-locale strings)
// ---------------------------------------------------------------------------

const enHomeCards = [
  {
    title: "What is an agent?",
    description:
      "The six-module creature derivation — controller, input, trigger, tool, sub-agent, output — built up from a chat bot in four stages.",
    to: "/docs/concepts/foundations/what-is-an-agent",
  },
  {
    title: "First creature tutorial",
    description:
      "Author a creature config, run it in CLI / TUI / web modes, customise the prompt and tools.",
    to: "/docs/tutorials/first-creature",
  },
  {
    title: "First terrarium tutorial",
    description:
      "Wire two creatures through channels and output_wiring, then add a root to get a single conversational surface.",
    to: "/docs/tutorials/first-terrarium",
  },
  {
    title: "Terrariums guide",
    description:
      "Channels vs. output wiring, privileged nodes, hot-plug, observation — the practical how-to for the Terrarium runtime engine.",
    to: "/docs/guides/terrariums",
  },
  {
    title: "Studio guide",
    description:
      "Use the Studio class to manage catalog, identity, active sessions, saved sessions, attach policies, and editor workflows.",
    to: "/docs/guides/studio",
  },
  {
    title: "Configuration reference",
    description:
      "Every field for creatures, terrariums, LLM profiles, MCP servers, compaction, plugins, and output wiring.",
    to: "/docs/reference/configuration",
  },
  {
    title: "ROADMAP",
    description:
      "What shipped in 1.0.x and what we're still exploring for terrariums, UI, memory, and integrations.",
    href: "https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md",
  },
]

const zhTWHomeCards = [
  {
    title: "什麼是 agent？",
    description:
      "從聊天機器人出發，分四個階段建立生物的六模組結構：控制器、輸入、觸發器、工具、子代理、輸出。",
    to: "/docs/concepts/foundations/what-is-an-agent",
  },
  {
    title: "第一隻生物",
    description:
      "撰寫生物設定，在 CLI / TUI / 網頁模式中執行，調整提示詞與工具。",
    to: "/docs/tutorials/first-creature",
  },
  {
    title: "第一個生態瓶",
    description:
      "用頻道與 output_wiring 把兩隻生物串起來，再加一個 root 提供單一對話介面。",
    to: "/docs/tutorials/first-terrarium",
  },
  {
    title: "生態瓶使用指南",
    description:
      "頻道 vs. 輸出接線、特權節點、熱插拔、觀察機制 — Terrarium 執行引擎的實務 how-to。",
    to: "/docs/guides/terrariums",
  },
  {
    title: "Studio 使用指南",
    description:
      "使用 Studio 類別管理 catalog、identity、執行中 session、保存的 session、attach policy 與編輯器流程。",
    to: "/docs/guides/studio",
  },
  {
    title: "設定參考",
    description:
      "生物、生態瓶、LLM 設定檔、MCP 伺服器、上下文壓縮、外掛、輸出接線的所有欄位。",
    to: "/docs/reference/configuration",
  },
  {
    title: "ROADMAP",
    description:
      "1.0.x 已釋出的項目，以及生態瓶、UI、記憶、整合方面仍在探索的方向。",
    href: "https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md",
  },
]

const zhCNHomeCards = [
  {
    title: "什么是 agent？",
    description:
      "从聊天机器人出发，分四个阶段建立智能体的六模块结构：控制器、输入、触发器、工具、子代理、输出。",
    to: "/docs/concepts/foundations/what-is-an-agent",
  },
  {
    title: "第一个智能体",
    description:
      "编写智能体配置，在 CLI / TUI / 网页模式中运行，调整提示词与工具。",
    to: "/docs/tutorials/first-creature",
  },
  {
    title: "第一个生态瓶",
    description:
      "用频道与 output_wiring 把两个智能体串起来，再加一个 root 提供单一对话界面。",
    to: "/docs/tutorials/first-terrarium",
  },
  {
    title: "生态瓶使用指南",
    description:
      "频道 vs. 输出接线、特权节点、热插拔、观察机制 — Terrarium 运行引擎的实用 how-to。",
    to: "/docs/guides/terrariums",
  },
  {
    title: "Studio 使用指南",
    description:
      "使用 Studio 类管理 catalog、identity、运行中 session、保存的 session、attach policy 与编辑器流程。",
    to: "/docs/guides/studio",
  },
  {
    title: "配置参考",
    description:
      "智能体、生态瓶、LLM 配置文件、MCP 服务器、上下文压缩、插件、输出接线的所有字段。",
    to: "/docs/reference/configuration",
  },
  {
    title: "ROADMAP",
    description:
      "1.0.x 已发布的项目，以及生态瓶、UI、记忆、集成方面仍在探索的方向。",
    href: "https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md",
  },
]

// ---------------------------------------------------------------------------
// Export
// ---------------------------------------------------------------------------

export default {
  docsDir: "./docs",
  projectRoot: ".",
  pages: "../site/src/pages.mjs",
  redirects: [
    ["/install.sh", `${installers}/install.sh`],
    ["/install.ps1", `${installers}/install.ps1`],
    ["/download", "/en/download"],
  ],
  url: "https://terrarium.kohaku-lab.org",
  defaultLocale: "en",
  // The URL of a page without a translation shows the English page.
  missingTranslation: "fallback",
  markdown: {
    stripTitleHeading: true,
  },
  locales: {
    en: {
      label: "English",
      docsSubdir: "en",
      homePage: "README.md",
      ui: "en",
      site: {
        ...brand,
        nav: siteNav("What you can build", "Build on it", "Download", "Docs"),
        description:
          "A universal framework for building self-driven agent systems. One substrate for creatures, sub-agents, terrariums, tools, triggers, channels, plugins, memory, and I/O.",
        editBaseUrl:
          "https://github.com/Kohaku-Lab/KohakuTerrarium/edit/main/docs/en/",
      },
      home: {
        kicker: "Framework for agents, not another agent",
        title: "KohakuTerrarium Docs",
        description:
          "Creatures compose horizontally into terrariums through channels and output wiring, vertically through sub-agents, and natively into Python via the compose algebra. The docs walk the concept model, the practical guides, the full configuration / API reference, and the runnable tutorials.",
        actions: [
          { text: "Getting started", to: "/docs/guides/getting-started" },
          {
            text: "GitHub",
            href: "https://github.com/Kohaku-Lab/KohakuTerrarium",
            variant: "secondary",
          },
          {
            text: "kt-biome (showcase pack)",
            href: "https://github.com/Kohaku-Lab/kt-biome",
            variant: "secondary",
          },
        ],
        cards: enHomeCards,
      },
      sidebar: sidebar("en"),
    },
    "zh-TW": {
      label: "繁體中文",
      docsSubdir: "zh-TW",
      homePage: "README.md",
      ui: "zh-TW",
      site: {
        ...brand,
        nav: siteNav("可以養什麼", "自己蓋", "下載", "文件"),
        description:
          "一個通用的代理系統框架。生物、子代理、生態瓶、工具、觸發器、頻道、外掛、記憶、I/O 共用同一套底層機制。",
        editBaseUrl:
          "https://github.com/Kohaku-Lab/KohakuTerrarium/edit/main/docs/zh-TW/",
      },
      home: {
        kicker: "框架是用來建 agent 的,而不是又一個 agent",
        title: "KohakuTerrarium 文件",
        description:
          "生物透過頻道與輸出接線橫向組合為生態瓶,透過子代理進行縱向分解,並可藉由 compose 代數原生嵌入 Python。文件涵蓋概念模型、實務指南、完整設定與 API 參考,以及可實際操作的教學。",
        actions: [
          { text: "快速開始", to: "/docs/guides/getting-started" },
          {
            text: "GitHub",
            href: "https://github.com/Kohaku-Lab/KohakuTerrarium",
            variant: "secondary",
          },
          {
            text: "kt-biome (官方套件)",
            href: "https://github.com/Kohaku-Lab/kt-biome",
            variant: "secondary",
          },
        ],
        cards: zhTWHomeCards,
      },
      sidebar: sidebar("zh-TW"),
    },
    "zh-CN": {
      label: "简体中文",
      docsSubdir: "zh-CN",
      homePage: "README.md",
      ui: "zh-CN",
      site: {
        ...brand,
        nav: siteNav("可以养什么", "自己盖", "下载", "文档"),
        description:
          "一个通用的代理系统框架。智能体、子代理、生态瓶、工具、触发器、频道、插件、记忆、I/O 共用同一套底层机制。",
        editBaseUrl:
          "https://github.com/Kohaku-Lab/KohakuTerrarium/edit/main/docs/zh-CN/",
      },
      home: {
        kicker: "框架是用来建 agent 的，不是又一个 agent",
        title: "KohakuTerrarium 文档",
        description:
          "智能体通过频道与输出接线横向组成生态瓶，通过子代理进行纵向分解，并可借由 compose 代数原生嵌入 Python。文档涵盖概念模型、实用指南、完整配置与 API 参考，以及可实际操作的教程。",
        actions: [
          { text: "快速开始", to: "/docs/guides/getting-started" },
          {
            text: "GitHub",
            href: "https://github.com/Kohaku-Lab/KohakuTerrarium",
            variant: "secondary",
          },
          {
            text: "kt-biome (官方套件)",
            href: "https://github.com/Kohaku-Lab/kt-biome",
            variant: "secondary",
          },
        ],
        cards: zhCNHomeCards,
      },
      sidebar: sidebar("zh-CN"),
    },
  },
}
