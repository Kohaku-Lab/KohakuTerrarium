<template>
  <component :is="PAGES[row.kind]" :key="id" :row="row" :at="at">
    <template #changed><PartTag v-if="changed" class="ml-auto" :ids="[id]" :text="t('design.written')" /></template>
    <template #users>
      <p v-if="at?.error.value" class="kt-text-caption text-coral pt-4 [overflow-wrap:anywhere]" role="alert" data-test="design-part-error">{{ at.error.value }}</p>
      <PartUsers :users="at?.part.value?.users">
        <button v-if="mayGo" type="button" class="st-do kt-text-body mt-3.5" data-test="design-part-remove" @click="remove"><span class="i-carbon-subtract" aria-hidden="true" />{{ t("design.users.remove", { name: title }) }}</button>
        <p v-else class="st-mute kt-text-caption mt-3">{{ t(row.kind === "servers" ? "design.server.shared" : "design.shelf.inherited") }}</p>
      </PartUsers>
    </template>
  </component>
</template>

<script setup>
import { computed } from "vue"

import PartTag from "@/features/studio/design/changes/PartTag.vue"
import { partId } from "@/features/studio/design/changes/units"
import { kindOfPart } from "@/features/studio/design/kinds"
import PartUsers from "@/features/studio/design/part/PartUsers.vue"
import PluginPart from "@/features/studio/design/part/PluginPart.vue"
import ServerPart from "@/features/studio/design/part/ServerPart.vue"
import SkillPart from "@/features/studio/design/part/SkillPart.vue"
import SubagentPart from "@/features/studio/design/part/SubagentPart.vue"
import ToolPart from "@/features/studio/design/part/ToolPart.vue"
import { usePart } from "@/features/studio/design/part/usePart"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The page of one part of the creature, by its kind; at its end who has it, and the button
 * that takes it away. Another part gets another page: give it a `key`.
 */
const props = defineProps({
  /** As `madeOf` gives it. */
  row: { type: Object, required: true },
})

const PAGES = { tools: ToolPart, subagents: SubagentPart, skills: SkillPart, plugins: PluginPart, servers: ServerPart }

const { t } = useI18n()
const { close, creature, title, units } = useDesign()

/** The server knows nothing more of an MCP server than its entry says. */
const at = props.row.kind === "servers" ? undefined : usePart(() => props.row, kindOfPart(props.row.kind).entry || "skill")
const id = computed(() => partId(props.row.kind, props.row.name))
const changed = computed(() => units.changed.value.has(id.value))
/** What comes from the creature it is built on, or from the settings, stays. */
const mayGo = computed(() => props.row.kind === "skills" || !!props.row.entry)

function remove() {
  const { kind, name, own } = props.row
  close()
  if (kind === "servers") {
    const left = creature.mcpServers.filter((one) => one.name !== name)
    creature.patch("mcp_servers", left.length ? left : undefined)
  } else if (kind !== "skills") creature.removeModule(kindOfPart(kind).entry, name)
  else if (own) {
    for (const file of Object.keys(creature.prompts)) if (file.startsWith(`prompts/skills/${name}/`)) creature.setPromptFile(file)
  } else {
    const left = (creature.config.skills || []).filter((one) => one !== name)
    creature.patch("skills", left.length ? left : undefined)
  }
}
</script>
