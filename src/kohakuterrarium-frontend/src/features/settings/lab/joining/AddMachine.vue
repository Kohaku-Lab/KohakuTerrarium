<template>
  <SettingsGroup data-place="machines-add">
    <SettingsRow :title="t('joining.add')" :hint="t('joining.add.hint')" wraps>
      <template v-if="reachesOut" #detail>
        <p class="kt-text-caption mt-1 text-warm-500">{{ t("joining.add.firewall", { port: joining.port }) }}</p>
      </template>
      <KButton size="sm" variant="ghost" data-control="machine.name" @click="ask">{{ t("joining.add.more") }}</KButton>
      <KButton size="sm" variant="primary" icon="i-carbon-copy" data-control="machine.add" @click="copy">{{ t("joining.add.copy") }}</KButton>
    </SettingsRow>
    <JoinCommand v-model="asking" />
  </SettingsGroup>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { joinEncryption } from "@/features/cluster/joinAddress"
import JoinCommand from "@/features/settings/lab/joining/JoinCommand.vue"
import { useJoiningStore } from "@/features/settings/lab/joining/joining"
import { copyText } from "@/platform/clipboard/clipboard"
import { useI18n } from "@/platform/i18n/i18n"

/** One line to copy that brings another machine in, while they may join. */
const { t } = useI18n()
const joining = useJoiningStore()
const asking = ref(false)
const reachesOut = computed(() => joinEncryption(joining.address) === "unencrypted")

async function ask() {
  await joining.prepare()
  asking.value = Boolean(joining.token)
}

async function copy() {
  await joining.prepare()
  if (!joining.token) return
  try {
    await copyText(joining.command())
    ElMessage.success(t("cluster.wizard.copied"))
  } catch {
    // There it can be selected by hand.
    asking.value = true
  }
}
</script>
