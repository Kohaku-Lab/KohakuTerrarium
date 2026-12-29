<template>
  <SettingsGroup v-if="open || refused || names.length" data-place="public-requests" :title="t('remote.public.title')">
    <SettingsRow v-for="name in names" :key="name" :title="t('remote.public.letIn', { name })" :hint="t('remote.public.letInHint')" :data-public="name">
      <KButton size="sm" :disabled="remote.busy" data-action="take-away-name" @click="remote.setPublic(false, name)">{{ t("common.remove") }}</KButton>
    </SettingsRow>
    <SettingsRow v-if="open" :title="t('remote.public.allowed')" :hint="t('audit.reach.public_allowed.meaning')" data-public="allowed">
      <KButton size="sm" :disabled="remote.busy" data-action="refuse-public" @click="remote.setPublic(false)">{{ t("remote.public.refuse") }}</KButton>
    </SettingsRow>
    <SettingsRow v-else-if="refused" :title="t('remote.public.refused', { name: refused.address || refused.name || t('remote.public.unnamed') })" :hint="consequence" :status="relativeTime(refused.at * 1000, locale.locale)" data-public="refused">
      <KButton size="sm" :disabled="remote.busy" data-action="allow-public" @click="remote.setPublic(true, rules.app ? refused.name : undefined)">{{ t("remote.public.allow") }}</KButton>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"

/**
 * Requests through somebody's own tunnel to a KT without a login: the last refused one, or that
 * they are let in. The desktop app lets them in by the name of their address, each by itself.
 */
const { t } = useI18n()
const locale = useLocaleStore()
const remote = useRemoteAccessStore()

const rules = computed(() => remote.status.public)
const names = computed(() => (rules.value?.login ? [] : rules.value?.names || []))
const open = computed(() => Boolean(rules.value?.allowed && !rules.value.login && !rules.value.app))
const refused = computed(() => (rules.value?.login ? null : rules.value?.refused))
/** What the button does. */
const consequence = computed(() => (rules.value.app ? t("remote.public.letInHint") : `${t("remote.public.refusedHint")} ${t("remote.public.websites")}`))
</script>
