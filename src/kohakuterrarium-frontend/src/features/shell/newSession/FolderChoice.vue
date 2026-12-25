<template>
  <FolderSheet v-if="isCompact && open" :initial="initial" :node="node" :title="title" @close="open = false" @back="open = false" @pick="choose" />
  <DirectoryPicker v-else-if="!isCompact && used" v-model="open" :initial-path="initial" :on-node="node" :title="title || t('touch.new.where')" append-to-body @pick="choose" />
</template>

<script setup>
import { useOnce } from "@/design/dom/useOnce"
import { DirectoryPicker } from "@/design/dialog/laterDialogs"
import { FolderSheet } from "@/features/shell/newSession/laterFolderSheet"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** Choose a folder of machine `node`: a dialog, on a phone a sheet. `pick` gives the path. */
defineProps({
  initial: { type: String, default: "" },
  node: { type: String, default: "_host" },
  /** What the folder is for, when it is not the one to work in. */
  title: { type: String, default: "" },
})
const emit = defineEmits(["pick"])
const open = defineModel({ type: Boolean, default: false })

const { t } = useI18n()
const { isCompact } = useDensity()
const used = useOnce(open)

function choose(path) {
  open.value = false
  emit("pick", path)
}
</script>
