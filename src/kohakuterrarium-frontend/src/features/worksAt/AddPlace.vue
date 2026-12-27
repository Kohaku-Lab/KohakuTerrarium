<template>
  <ModalShell :title="t('worksAt.add')" @close="$emit('close')">
    <div class="flex flex-col gap-4" data-test="add-place">
      <Segments v-model="way" :options="ways" :label="t('worksAt.add')" test-id="add-place-way" />
      <AddServer v-if="way === 'server'" :node="node" @added="added" />
      <AddContainer v-else-if="way === 'container'" :node="node" @added="added" />
      <AddCaller v-else @added="added" @left="$emit('left')" />
    </div>
  </ModalShell>
</template>

<script setup>
import { computed, ref } from "vue"

import Segments from "@/design/choice/Segments.vue"
import ModalShell from "@/design/ModalShell.vue"
import AddCaller from "@/features/worksAt/AddCaller.vue"
import AddContainer from "@/features/worksAt/AddContainer.vue"
import AddServer from "@/features/worksAt/AddServer.vue"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * A new place to work at: a server reached with SSH, a container, or a machine that calls
 * KT. It is tried first; `added` gives `{ place, folder }` to choose at once. `node` is the
 * machine whose KT will reach it, and only the server itself can be called.
 */
const props = defineProps({
  node: { type: String, default: "_host" },
  /** The way it opens with: `server`, `container` or `calls`. */
  first: { type: String, default: "server" },
})
const emit = defineEmits(["close", "added", "left"])

const { t } = useI18n()
const way = ref(props.first)
const ways = computed(() => ["server", "container", ...(props.node === "_host" ? ["calls"] : [])].map((id) => ({ id, label: t(`worksAt.way.${id}`) })))

function added(place) {
  emit("added", place)
  emit("close")
}
</script>
