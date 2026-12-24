<template>
  <SettingsGroup v-if="open || refused" data-place="public-requests" :title="t('remote.public.title')">
    <SettingsRow v-if="open" :title="t('remote.public.allowed')" :hint="t('remote.public.allowedHint')" data-public="allowed">
      <KButton size="sm" :disabled="remote.busy" data-action="refuse-public" @click="remote.setPublic(false)">{{ t("remote.public.refuse") }}</KButton>
    </SettingsRow>
    <SettingsRow v-else :title="t('remote.public.refused', { name: refused.name || t('remote.public.unnamed') })" :hint="t('remote.public.refusedHint')" :status="relativeTime(refused.at * 1000, locale.locale)" data-public="refused">
      <KButton size="sm" :disabled="remote.busy" data-action="allow-public" @click="remote.setPublic(true)">{{ t("remote.public.allow") }}</KButton>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"

/** Requests through somebody's own tunnel to a KT without a login: the last refused one, or that they are let in. */
const { t } = useI18n()
const locale = useLocaleStore()
const remote = useRemoteAccessStore()

const rules = computed(() => remote.status.public)
const open = computed(() => Boolean(rules.value?.allowed && !rules.value.login))
const refused = computed(() => (rules.value?.login ? null : rules.value?.refused))
</script>
