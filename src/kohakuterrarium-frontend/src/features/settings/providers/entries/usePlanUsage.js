import { computed, onBeforeUnmount, reactive, watch } from "vue"

import { useProviderUsage } from "@/features/settings/account/providerUsage"
import { useResetCards } from "@/features/settings/providers/entries/useResetCards"
import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * What is left of the subscription behind a row, for a provider that can tell it. `backend`,
 * `node`, `ready` (whether its login works) and `login` (another value after another login) are
 * getters. `shown` are the props of `PlanUsage`, null while there is nothing to show; `item` is the
 * entry of the menu that asks again, and `use` uses up a reset card of the plan.
 */
export function usePlanUsage(backend, node, ready, login = () => "") {
  const { t } = useI18n()
  const load = (at) => settingsAPI.getPlanUsage(backend().name, at)
  const plan = useProviderUsage(load, { t, fallbackKey: "providers.usage.failed" })
  const refresh = () => plan.refresh(node())
  const cards = useResetCards(() => backend().name, node, refresh)
  const asked = computed(() => Boolean(backend().plan_windows && ready()))

  watch(
    [asked, node, login],
    ([can, at], [, before]) => {
      if (!can || at !== before) plan.invalidate(at)
      if (can) refresh()
    },
    { immediate: true },
  )
  onBeforeUnmount(() => plan.invalidate())

  // The provider was asked and did not answer; one of which nothing is known says nothing.
  const error = computed(
    () =>
      plan.error.value ||
      (plan.usage.value?.status === "unavailable" ? t("providers.usage.failed") : ""),
  )
  const known = computed(() => plan.usage.value?.status === "ok")
  return reactive({
    shown: computed(() =>
      asked.value && (known.value || error.value)
        ? {
            usage: plan.usage.value,
            error: error.value,
            stale: plan.stale.value,
            usingId: cards.usingId.value,
          }
        : null,
    ),
    item: computed(
      () =>
        asked.value &&
        (known.value || error.value) && {
          id: "refresh",
          label: t("providers.do.refresh"),
          run: refresh,
        },
    ),
    use: cards.use,
  })
}
