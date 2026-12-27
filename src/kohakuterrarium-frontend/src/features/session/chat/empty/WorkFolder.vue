<template>
  <div v-if="folder" class="max-w-full flex flex-col items-center gap-1 kt-text-caption text-warm-500" data-test="work-folder">
    <SiteChip v-if="elsewhere(creature)" :node-id="elsewhere(creature)" always-show data-test="work-folder-machine" />
    <button type="button" class="kt-tap-around max-w-full flex items-center gap-1.5 px-1.5 py-0.5 rounded bg-transparent border-none kt-text-body text-warm-500 hover:text-warm-700 dark:hover:text-warm-300 disabled:opacity-60" :title="signsShown(folder)" :aria-label="t('folder.change', { path: signsShown(folder) })" :disabled="moving" data-test="work-folder-choose" @click="choosing = true">
      <span class="shrink-0" :class="moving ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-folder'" />
      <span class="min-w-0 truncate font-mono">{{ signsShown(pathEnd(folder, isCompact ? 28 : 56)) }}</span>
      <span class="shrink-0 underline underline-offset-2">{{ t("folder.other") }}</span>
    </button>
    <p v-if="error" class="m-0 text-[var(--kg-ink-coral)] break-words" role="alert" data-test="work-folder-error">{{ error }}</p>
    <FolderChoice v-model="choosing" :initial="folder" :node="creature.files_node || creature.home_node || '_host'" @pick="move" />
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed, ref, watch } from "vue"

import SiteChip from "@/features/cluster/SiteChip.vue"
import { creatureOfTab, elsewhere } from "@/state/sessions/members/creatures"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { errorText } from "@/features/session/settings/settingsModel"
import { useV2T } from "@/platform/i18n/sessionTexts"
import FolderChoice from "@/features/files/choosing/FolderChoice.vue"
import { pathEnd } from "@/state/waiting/approval"
import { terrariumAPI } from "@/platform/api/api"
import { useDensity } from "@/platform/device/useDensity"

/**
 * The folder the creature of an empty chat works in, and the choice of another.
 * Creatures beside it that have not worked yet go along.
 */
const props = defineProps({ tabKey: { type: String, default: null } })

const ctx = useSessionV2()
const t = useV2T()
const { isCompact } = useDensity()
const choosing = ref(false)
const moving = ref(false)
const error = ref("")
const creature = computed(() => creatureOfTab(ctx.instance.value, props.tabKey, ctx.chat._rootSourceName))
// An agent outside KT works where it was started.
const folder = computed(() => (creature.value?.guest ? "" : creature.value?.pwd || ""))

watch(
  () => props.tabKey,
  () => (error.value = ""),
)

async function move(path) {
  if (moving.value || path === folder.value) return
  const key = props.tabKey
  moving.value = true
  error.value = ""
  try {
    await terrariumAPI.setWorkingDir(ctx.sessionId.value, creature.value.name, path, { withUnused: true })
    await ctx.refresh()
  } catch (err) {
    if (props.tabKey === key) error.value = errorText(err)
  } finally {
    moving.value = false
  }
}
</script>
