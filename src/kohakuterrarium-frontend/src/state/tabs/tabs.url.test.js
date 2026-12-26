// @vitest-environment node
import { expect, it } from "vitest"

import { buildStudioTabId, parseTabId } from "@/state/tabs/tabsUrl"

it.each(["garbage:foo", "", "nonexistent-singleton"])("%j is no tab", (id) => {
  expect(parseTabId(id)).toBeNull()
})

it.each([
  ["dashboard", { kind: "dashboard" }],
  ["catalog", { kind: "catalog" }],
  ["settings", { kind: "settings" }],
  ["attach:alice", { kind: "attach", target: "alice" }],
  ["inspect:alice", { kind: "inspector", target: "alice" }],
  ["session:2026-04-29", { kind: "session-viewer", name: "2026-04-29" }],
  ["code-editor:src-foo", { kind: "code-editor", slug: "src-foo" }],
])("%s says which tab it is", (id, tab) => {
  expect(parseTabId(id)).toEqual({ id, ...tab })
})

it.each([
  { entityKind: "workspace" },
  { entityKind: "creature", entity: "alice" },
  { entityKind: "module", entity: "my:tool", moduleKind: "tools" },
])("a Studio tab in a Windows folder comes back whole: $entityKind", (made) => {
  const workspace = "C:\\Users\\me\\my-workspace"
  const id = buildStudioTabId({ workspace, ...made })
  expect(parseTabId(id)).toMatchObject({
    kind: "studio-editor",
    id,
    workspace,
    entity: made.entity ?? workspace,
    entityKind: made.entityKind,
    ...(made.moduleKind && { module_kind: made.moduleKind }),
  })
})
