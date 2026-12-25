import { expect, it } from "vitest"

import { answers } from "./match"
import { parse } from "@/features/shell/palette/find/useFinds"

const GROUPS = [
  {
    id: "pages",
    entries: [
      { id: "history", label: "History", description: "Every saved session" },
      { id: "pearls", label: "Pearls", words: "canvas document" },
      { id: "wall", label: "Firewall", words: "" },
    ],
  },
  {
    id: "settings",
    entries: [
      { id: "ruby", label: "Ruby", also: "gem" },
      { id: "chat", label: "Gem in a chat app" },
      { id: "look", label: "外觀", words: "主題 深色 language" },
      { id: "canvas", label: "Canvas size", words: "" },
    ],
  },
]
const found = (text) =>
  answers(GROUPS, text).map((group) => [group.id, ...group.entries.map((entry) => entry.id)])

it.each([
  // The name itself comes before a word for it.
  [
    "canvas",
    [
      ["settings", "canvas"],
      ["pages", "pearls"],
    ],
  ],
  [
    "CANV",
    [
      ["settings", "canvas"],
      ["pages", "pearls"],
    ],
  ],
  ["深色", [["settings", "look"]]],
  ["gem", [["settings", "ruby", "chat"]]],
  // Every word that was typed counts.
  ["canvas doc", [["pages", "pearls"]]],
  ["canvas zebra", []],
  ["wall", [["pages", "wall"]]],
  // Loose letters answer only when nothing else does.
  ["hsty", [["pages", "history"]]],
  ["age", []],
  ["zebra", []],
])("%s finds %j", (text, expected) => expect(found(text)).toEqual(expected))

it.each([
  ["#  plan b ", { kinds: ["sessions"], text: "plan b" }],
  ["/", { kinds: ["settings", "pages"], text: "" }],
  [" plan #2 ", { kinds: null, text: "plan #2" }],
])("%j asks for %j", (query, expected) => expect(parse(query)).toEqual(expected))
