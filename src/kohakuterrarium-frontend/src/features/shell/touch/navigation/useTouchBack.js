import { computed } from "vue"

import { useShellKind } from "@/platform/device/useShellKind"
import { HOME, pageLevel } from "@/platform/navigation/stack"
import { backOnePage } from "@/platform/navigation/touchHistory"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

/**
 * Back from a button on the page: to the page behind this one, or the Lab when
 * there is none. Beside the left column a session or main page is `alone`:
 * nothing is behind it that is not already on the screen.
 */
export function useTouchBack() {
  const tabs = useTabsStore()
  const { columns } = useShellKind()
  const alone = computed(() => columns.value === 2 && pageLevel(tabs.activeId || HOME) < 3)
  function back() {
    if (!backOnePage()) tabs.openTab({ kind: HOME, id: HOME })
  }
  return { back, alone }
}
