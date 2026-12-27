import { ElMessage } from "element-plus"
import { computed, toValue } from "vue"

import { errorOf } from "@/features/setup/sessions"
import { setupAPI } from "@/state/setup/setupApi"
import { loadSetup, setup } from "@/state/setup/state"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The logins of other programs KT reads for a provider, one of `sources`: a `note` that says so,
 * and as `items` of its menu the way to stop it, after which `changed` is called. Only the host
 * tells of them, so there are none of another `node`.
 */
export function useBorrowedLogin(sources, node, changed) {
  const { t } = useI18n()
  const logins = computed(() =>
    toValue(node) === "_host" && setup.view?.audience === "owner"
      ? setup.view.logins.filter((one) => sources.includes(one.source))
      : [],
  )
  const note = computed(() =>
    logins.value.map((one) => t("providers.borrowed", { login: one.title.text })).join(" "),
  )
  const items = computed(() =>
    logins.value.map((one) => ({
      id: `withdraw-${one.source}`,
      label: t("providers.do.withdraw", { login: one.title.text }),
      run: () => withdraw(one.source),
    })),
  )

  async function withdraw(source) {
    try {
      await setupAPI.withdraw(source)
      await loadSetup()
    } catch (err) {
      ElMessage.error(errorOf(err))
      return
    }
    changed()
  }

  return { note, items }
}
