<template>
  <SettingsGroup data-place="machines-ssh" :title="t('bySsh.title')" :description="t('bySsh.hint')" data-test="by-ssh">
    <form class="px-4 py-3 flex flex-col gap-3" @submit.prevent="add">
      <div class="flex flex-wrap items-center gap-2">
        <el-input v-model="text" class="flex-1 !min-w-48 md:!max-w-96" placeholder="user@server" spellcheck="false" autocomplete="off" autocapitalize="off" :aria-label="t('bySsh.login')" data-control="ssh.login" />
        <KButton size="sm" type="submit" variant="primary" :disabled="store.busy || !text.trim()" data-control="ssh.add">{{ t("bySsh.add") }}</KButton>
        <KButton size="sm" variant="ghost" :aria-expanded="more" data-control="ssh.more" @click="more = !more">{{ t("joining.more") }}</KButton>
      </div>
      <p v-if="error" class="m-0 kt-text-caption text-coral-shadow dark:text-coral-light" role="alert" data-test="ssh-error">{{ error }}</p>
      <label v-if="more" class="flex flex-col gap-1 kt-text-body text-warm-700 dark:text-warm-200">
        {{ t("bySsh.folder") }}
        <el-input v-model="folder" class="md:!max-w-96" placeholder="~/.local/share" spellcheck="false" autocomplete="off" data-control="ssh.folder" />
        <span class="kt-text-caption text-warm-500">{{ t("bySsh.folder.hint") }}</span>
      </label>
    </form>
    <WhoseMachine v-if="more" v-model="account" :title="t('joining.add.for')" :hint="t('afar.pair.for')" data-control="ssh.account" />
    <ServerRow v-for="server in servers" :key="server.id" :server="server" @remove="$emit('remove', server)" />
  </SettingsGroup>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import WhoseMachine from "@/features/settings/lab/joining/WhoseMachine.vue"
import { refusedText } from "@/features/settings/lab/ssh/reasons"
import ServerRow from "@/features/settings/lab/ssh/ServerRow.vue"
import { useSshServersStore } from "@/features/settings/lab/ssh/servers"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** One field and one button that make a server a machine, and below them how each stands. */
defineEmits(["remove"])

const { t } = useI18n()
const store = useSshServersStore()
const text = ref("")
const folder = ref("")
/** The account the machine is for; undefined for the user's own. */
const account = ref()
const more = ref(false)
const error = ref("")
/** The newest first, and before the others those that need a look. */
const servers = computed(() => {
  const newest = [...store.servers].reverse()
  return [...newest.filter((one) => one.state !== "connected"), ...newest.filter((one) => one.state === "connected")]
})
watch(text, () => (error.value = ""))

async function add() {
  if (!text.value.trim() || store.busy) return
  error.value = ""
  try {
    await store.add({ text: text.value.trim(), folder: folder.value.trim(), account: account.value })
    text.value = ""
  } catch (err) {
    error.value = refusedText(err, t)
  }
}
</script>
