<template>
  <div class="kt-v2-canvas h-full overflow-y-auto">
    <div class="container-page max-w-5xl">
      <div class="mb-4">
        <h1 v-if="!compact" class="kt-text-h2 font-bold text-warm-800 dark:text-warm-200">{{ t("admin.portal.title") }}</h1>
        <p class="text-secondary kt-text-body">{{ t("admin.portal.subtitle") }}</p>
      </div>

      <!-- Role gate (defense-in-depth — the launcher is already hidden
           for non-admins, and the backend 403s regardless). -->
      <div v-if="!auth.isAdmin" class="card p-8 text-center text-secondary">
        {{ t("admin.portal.notAuthorized") }}
      </div>

      <el-tabs v-else v-model="activeTab">
        <el-tab-pane :label="t('admin.portal.tabs.users')" name="users">
          <UsersPane />
        </el-tab-pane>
        <el-tab-pane :label="t('admin.portal.tabs.invitations')" name="invitations">
          <InvitationsPane />
        </el-tab-pane>
        <el-tab-pane :label="t('admin.portal.tabs.security')" name="security">
          <SecurityPane />
        </el-tab-pane>
      </el-tabs>
    </div>
  </div>
</template>

<script setup>
import { ref } from "vue"
import { ElTabPane, ElTabs } from "element-plus"

import InvitationsPane from "@/features/accounts/admin/InvitationsPane.vue"
import SecurityPane from "@/features/accounts/admin/SecurityPane.vue"
import UsersPane from "@/features/accounts/admin/UsersPane.vue"
import { useAuthStore } from "@/platform/hosts/auth"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/accountsTexts"

// Accept the tab spec TabContent passes so the registry mount is clean,
// even though this tab needs no per-tab params.
defineProps({ tab: { type: Object, default: null } })

const auth = useAuthStore()
const { t } = useI18n()
// The touch shell writes the name of the page above it.
const { compact } = useShellKind()

const activeTab = ref("users")
</script>
