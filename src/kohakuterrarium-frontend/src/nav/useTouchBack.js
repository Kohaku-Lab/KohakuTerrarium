import { HOME } from "@/nav/stack"
import { backOnePage } from "@/nav/touchHistory"
import { useTabsStore } from "@/stores/tabs"

/** Back from a button on the page: to the page behind this one, or the Lab when there is none. */
export function useTouchBack() {
  const tabs = useTabsStore()
  function back() {
    if (!backOnePage()) tabs.openTab({ kind: HOME, id: HOME })
  }
  return { back }
}
