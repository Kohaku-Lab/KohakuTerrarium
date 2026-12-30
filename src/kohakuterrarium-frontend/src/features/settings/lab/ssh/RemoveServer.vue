<template>
  <ModalShell :title="t('bySsh.remove.title', { name: server.name })" @close="$emit('close')">
    <div class="flex flex-col gap-2" data-test="ssh-remove">
      <template v-if="missing">
        <p class="m-0 kt-text-body text-warm-700 dark:text-warm-200" role="alert" data-test="ssh-missing">{{ missing }}</p>
        <p v-if="busy !== null" class="m-0 kt-text-caption text-warm-500" role="status">{{ t("bySsh.remove.busy") }}</p>
        <p v-if="error" class="m-0 kt-text-caption text-coral-shadow dark:text-coral-light" role="alert">{{ error }}</p>
        <div class="flex flex-wrap justify-end gap-2">
          <KButton size="sm" variant="danger" :disabled="busy !== null" data-control="ssh.remove-anyway" @click="remove(true, true)">{{ t("bySsh.remove.anyway") }}</KButton>
          <KButton size="sm" variant="primary" :disabled="busy !== null" @click="$emit('close')">{{ t("bySsh.remove.keep") }}</KButton>
        </div>
      </template>
      <template v-else-if="!done">
        <button v-for="there in [true, false]" :key="there" type="button" :class="ROW" :disabled="busy !== null" :data-control="there ? 'ssh.remove-all' : 'ssh.remove-only'" @click="remove(there)">
          <span :class="busy === there ? 'i-carbon-circle-dash animate-spin' : there ? 'i-carbon-clean' : 'i-carbon-subtract'" class="mt-0.5 shrink-0" />
          <span class="min-w-0">
            <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t(there ? "bySsh.remove.all" : "bySsh.remove.only") }}</span>
            <span class="block kt-text-caption text-warm-500 break-words">{{ there ? t("bySsh.remove.all.hint", { folder }) : t("bySsh.remove.only.hint") }}</span>
          </span>
        </button>
        <p v-if="busy !== null" class="m-0 kt-text-caption text-warm-500" role="status">{{ t("bySsh.remove.busy") }}</p>
        <p v-if="error" class="m-0 kt-text-caption text-coral-shadow dark:text-coral-light" role="alert">{{ error }}</p>
      </template>
      <template v-else>
        <p class="m-0 kt-text-body text-warm-700 dark:text-warm-200">{{ t("bySsh.remove.left", { folder: done.left }) }}</p>
        <CommandLine v-if="done.do" :command="done.do" />
      </template>
    </div>
  </ModalShell>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import { signsShown } from "@/design/format/signs"
import KButton from "@/design/ActionButton.vue"
import ModalShell from "@/design/ModalShell.vue"
import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import { refusedText } from "@/features/settings/lab/ssh/reasons"
import { useSshServersStore } from "@/features/settings/lab/ssh/servers"
import { useI18n } from "@/platform/i18n/i18n"

/** Two ways to be done with a server: with what KT put there, or without touching that. */
const props = defineProps({ server: { type: Object, required: true } })
const emit = defineEmits(["close", "removed"])

const ROW = "kt-v2-edge kt-v2-panel w-full px-3 py-2.5 flex items-start gap-2.5 text-left rounded-lg border text-warm-600 dark:text-warm-300 hover:border-iolite/50 disabled:opacity-60"

const { t } = useI18n()
const store = useSshServersStore()
/** Which of the two runs, null for none. */
const busy = ref(null)
const error = ref("")
/** The question before what did not come over from there is lost. */
const missing = ref("")
/** The answer of a removal that left something the user wanted gone. */
const done = ref(null)
const folder = computed(() => signsShown(props.server.there.folder || "~/.local/share/kohakuterrarium"))

onMounted(() => {
  // What is there belongs to another row.
  if (props.server.reason?.code === "already") remove(false)
})

async function remove(there, anyway = false) {
  busy.value = there
  error.value = ""
  try {
    const said = await store.remove(props.server.id, there, anyway)
    emit("removed", said)
    if (there && said.left) {
      done.value = said
      return
    }
    ElMessage.success(t("afar.paired.removed", { name: props.server.name }))
    emit("close")
  } catch (err) {
    const told = refusedText(err, t)
    if (err?.response?.data?.detail?.code === "not_brought") missing.value = told
    else error.value = told
  } finally {
    busy.value = null
  }
}
</script>
