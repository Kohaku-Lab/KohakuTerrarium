<template>
  <button type="button" class="h-6 px-2 shrink-0 rounded-md inline-flex items-center gap-1 kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/10 disabled:opacity-50" :title="t('list.create')" :disabled="opening" data-test="drive-new" @click="open"><span :class="opening ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-add'" />{{ t("list.create") }}</button>
  <DriveEditor v-model="editing" append-to-body mode="create" :kinds="kinds" :creatures="creatures" :default-creature-id="focusedId" :saving="actions.saving.value" @create="create" />
</template>

<script setup>
import { computed, ref } from "vue"

import DriveEditor from "@/features/drives/DriveEditor.vue"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useSessionDrives } from "@/features/session/model/useSessionDrives"
import { focusedCreature } from "@/features/session/model/widgets/widgetData"
import { useDriveActions } from "@/features/drives/store/useDriveActions"
import { useDriveText } from "@/features/drives/store/useDriveText"
import { driveSettingsAPI } from "@/features/drives/store/driveSettingsApi"

/** The button that creates a drive or a goal, with its form. The form offers the kinds the session's machine runs now, goals first, for the creature whose conversation is open. */
const ctx = useSessionV2()
const { t } = useDriveText()
const { store } = useSessionDrives(ctx)
const actions = useDriveActions(store, { sessionId: ctx.sessionId })

const editing = ref(false)
const opening = ref(false)
const kinds = ref([])
const creatures = computed(() => ctx.instance.value?.creatures || [])
const focusedId = computed(() => {
  const name = focusedCreature(ctx.instance.value, ctx.chat.activeTab, ctx.chat._rootSourceName)
  return creatures.value.find((c) => c.name === name)?.creature_id || ""
})

async function readKinds() {
  try {
    const status = await driveSettingsAPI.runtimeStatus(ctx.instance.value?.home_node || "_host")
    const found = new Set((status?.registrations || []).map((r) => r.kind).filter(Boolean))
    return [...found].sort((a, b) => Number(b === "goal") - Number(a === "goal"))
  } catch {
    return []
  }
}

async function open() {
  opening.value = true
  kinds.value = await readKinds()
  opening.value = false
  editing.value = true
}

async function create(request) {
  if (await actions.onCreate(request)) editing.value = false
}
</script>
