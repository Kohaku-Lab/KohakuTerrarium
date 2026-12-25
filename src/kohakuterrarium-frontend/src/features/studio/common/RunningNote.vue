<template>
  <div v-if="names.length" class="kt-v2-line shrink-0 flex items-center gap-2 px-4 py-1.5 border-b kt-text-caption text-warm-600 dark:text-warm-300" role="status" data-test="running-note">
    <span class="i-carbon-information text-iolite shrink-0" aria-hidden="true" />
    <span class="min-w-0 [overflow-wrap:anywhere]">{{ t("studioApp.running.note", { names: names.join(", ") }) }}</span>
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from "vue"

import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { sessionAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** After a save: the running sessions that keep these creatures of the workspace as they started. */
const props = defineProps({
  creatures: { type: Array, required: true },
  /** Changes with every save. */
  saves: { type: Number, default: 0 },
  /** Ids of sessions that take the files by themselves. */
  except: { type: Array, default: () => [] },
})

const { t } = useI18n()
const ws = useStudioWorkspaceStore()
const names = ref([])
let request = 0

async function look() {
  const id = ++request
  const refs = new Set(ws.creatures.filter((c) => props.creatures.includes(c.name)).map((c) => c.ref || c.path))
  let running = []
  try {
    if (refs.size) running = (await sessionAPI.listActive()).filter((one) => one.running && !props.except.includes(one.session_id))
  } catch {
    // Without the list there is nothing to say.
  }
  const sessions = await Promise.all(running.map((session) => sessionAPI.getActive(session.session_id).catch(() => null)))
  if (id !== request) return
  names.value = sessions.filter((session) => (session?.creatures || []).some((c) => refs.has(c.config_ref))).map((session) => session.name)
}

onMounted(look)
watch(() => props.saves, look)
</script>
