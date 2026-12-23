<template>
  <FolderSheet v-if="isCompact && open" :initial="initial" :remote="node !== '_host'" @close="open = false" @back="open = false" @pick="choose" />
  <DirectoryPicker v-else-if="!isCompact && used" v-model="open" :initial-path="initial" :on-node="node" @pick="choose" />
</template>

<script setup>
import { useOnce } from "@/design/dom/useOnce"
import { DirectoryPicker } from "@/design/dialog/laterDialogs"
import { FolderSheet } from "@/features/shell/touch/lazyParts"
import { useDensity } from "@/platform/device/useDensity"

/** Choose a folder of machine `node`: a dialog, on a phone a sheet. `pick` gives the path. */
defineProps({
  initial: { type: String, default: "" },
  node: { type: String, default: "_host" },
})
const emit = defineEmits(["pick"])
const open = defineModel({ type: Boolean, default: false })

const { isCompact } = useDensity()
const used = useOnce(open)

function choose(path) {
  open.value = false
  emit("pick", path)
}
</script>
