/** What there is of one kind to give the creature, and giving or taking it. */

import { computed, onMounted, ref, shallowRef, watch } from "vue"
import { ElMessage } from "element-plus"

import { workspaceModules } from "@/features/studio/app/studioKinds"
import { firstSaid } from "@/features/studio/common/firstSaid"
import { habitNow } from "@/features/studio/common/habits"
import { isPart } from "@/features/studio/design/kinds"
import { entryOf } from "@/features/studio/design/shelf/entryOf"
import { useDesign } from "@/features/studio/design/useDesign"
import { catalogAPI, moduleAPI } from "@/features/studio/store/api"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useI18n } from "@/platform/i18n/i18n"
import { tablesAge } from "@/platform/ws/serverChanges/tables"

/** Tools of a whole surface of KT, which reach a creature with its plugin or its team. */
const BY_THEMSELVES = /^(group_|browser_|computer_|mcp_)|^(send_channel|scratchpad|memory)$/

const sizes = shallowRef(null)
// The age of the server's tables when the sizes were asked for.
let sizesAge = -1

/** `kind` is one of `KINDS`. */
export function useShelf(kind) {
  const { t, describe } = useI18n()
  const { creature, effective, raised, skills } = useDesign()
  const catalog = useStudioCatalogStore()
  const ws = useStudioWorkspaceStore()
  const busy = ref("")

  async function readSizes() {
    if (sizesAge === tablesAge.value) return
    const mine = (sizesAge = tablesAge.value)
    const found = await catalogAPI.sizes().catch(() => null)
    if (mine !== sizesAge) return
    if (found) sizes.value = found
    else sizesAge = -1
  }
  onMounted(() => {
    void catalog.fetchAll()
    void readSizes()
  })
  watch(tablesAge, readSizes)

  const tokensOf = (name) => sizes.value?.[kind.id]?.[name] ?? null
  const fromOf = (source) =>
    !source || source === "builtin" ? t("design.shelf.builtin") : source.replace(/^package:/, "")

  function catalogRow(one) {
    const listed = effective.value?.[kind.id] || []
    const on = listed.includes(one.name)
    const about =
      kind.id === "plugins"
        ? habitNow({ ...one, description: describe(one) }, null, t)
        : firstSaid(describe(one))
    return {
      name: one.name,
      about,
      from: fromOf(one.source),
      tokens: tokensOf(one.name),
      on,
      // What comes from the creature it is built on stays.
      fixed: on && !creature.isWired(kind.entry, one.name),
      toggle: () => creature.toggleModule(kind.entry, one.name, entryOf(one)),
    }
  }

  /** A module of the workspace, which the server writes into the config. */
  function moduleRow(one) {
    const on = creature.isWired(kind.entry, one.name)
    return {
      name: one.name,
      about: firstSaid(describe(one)),
      from: t("design.shelf.yours"),
      tokens: tokensOf(one.name),
      on,
      fixed: false,
      async toggle() {
        if (on) return void creature.toggleModule(kind.entry, one.name)
        if (!(await raised.save())) return
        busy.value = one.name
        try {
          await moduleAPI.plug(kind.id, one.name, [creature.name])
          await creature.refresh()
          await raised.look()
        } catch (err) {
          ElMessage.error(err?.message || String(err))
        } finally {
          busy.value = ""
        }
      },
    }
  }

  function skillRow(one) {
    const asked = creature.config.skills || []
    const wild = asked.includes("*")
    const mine = !one.origin.startsWith("package")
    return {
      name: one.name,
      about: firstSaid(one.description),
      from: mine ? t("design.shelf.yours") : fromOf(one.origin),
      tokens: null,
      on: mine ? one.enabled !== false : wild || asked.includes(one.name),
      // The user's own go to every creature of theirs.
      fixed: mine || wild,
      why: mine ? t("design.shelf.everywhere") : "",
      toggle() {
        const next = asked.includes(one.name)
          ? asked.filter((name) => name !== one.name)
          : [...asked, one.name]
        creature.patch("skills", next.length ? next : undefined)
      },
    }
  }

  const rows = computed(() => {
    if (kind.id === "skills")
      return skills.value.filter((one) => one.origin !== "creature").map(skillRow)
    const listed = {
      tools: catalog.tools.filter((one) => !BY_THEMSELVES.test(one.name)),
      subagents: catalog.subagents,
      plugins: catalog.plugins.filter(isPart),
    }[kind.id]
    const own = workspaceModules(ws.summary).filter((one) => one.kind === kind.id)
    const mine = new Set(own.map((one) => one.name))
    return [...listed.filter((one) => !mine.has(one.name)).map(catalogRow), ...own.map(moduleRow)]
  })

  return { rows, busy }
}
