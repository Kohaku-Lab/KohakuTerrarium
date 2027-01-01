import { getCurrentInstance, h, render } from "vue"

import DialogFrame from "@/design/DialogFrame.vue"
import { lazyView } from "@/platform/pageVersion/lazyView"

const WholeWindow = lazyView(() => import("@/features/chat/whole/WholeWindow.vue"), {
  frame: DialogFrame,
})

/**
 * `open(props)` shows the props of `WholeWindow.vue` over the page. The window knows what the
 * component that asks for it knows, and stays when that one goes: a row leaves the page while
 * the conversation goes on.
 */
export function useWhole() {
  const { appContext, provides } = getCurrentInstance()
  return function open(props) {
    const place = document.body.appendChild(document.createElement("div"))
    const close = () => {
      render(null, place)
      place.remove()
    }
    const view = h(WholeWindow, { ...props, onClose: close })
    view.appContext = { ...appContext, provides }
    render(view, place)
  }
}
