/**
 * In the app of a phone, on the page of a computer: the app gets to know every address that
 * leads to this computer, and goes on at another one when this one is silent.
 */

import { watch } from "vue"

import { wayOn } from "@/features/accounts/hosts/places/useAppPlace"
import { useWaiting } from "@/features/waiting/useWaiting"
import { changeOver } from "@/platform/device/phoneApp"
import { hand, handAndHear } from "@/platform/device/phoneHands"
import { whatAnswers } from "@/platform/hosts/computer"
import { reloadPage } from "@/platform/pageVersion/reloadPage"
import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"
import { addressClosed } from "@/platform/ws/addressClosed"
import { serverSilent } from "@/platform/ws/serverSilent"
import { remoteAccessAPI } from "@/state/remote/api"
import { useTabsStore } from "@/state/tabs/tabs"

const LEARN_MS = 60_000
const LOOK_MS = 10_000
const FIELDS = "textarea, input:not([type]), input[type=text], [contenteditable=true]"

/** The app keeps each open address; one that is new to it gets a ticket to come in with. */
async function learn() {
  const { elsewhere: open, device } = await remoteAccessAPI.self()
  if (!Array.isArray(open)) return
  const { missing = [] } = hand("openNow", { open: open.map((one) => one.address) })
  for (const { address, stays } of open.filter((one) => missing.includes(one.address))) {
    const { ticket } = await remoteAccessAPI.elsewhere(address)
    hand("enter", { address, stays, ticket, device: device.id })
  }
}

/** Whether something the user typed or sent here would stay behind. */
const hasUnsent = () =>
  useWaiting().unsentCount.value > 0 ||
  [...document.querySelectorAll(FIELDS)].some(
    (field) => field.getClientRects().length && (field.value ?? field.textContent).trim(),
  )

/** Show the conversation on the screen at the other address. */
function showAt(address) {
  const { kind, target } = useTabsStore().activeTab || {}
  const path = kind === "attach" ? `/?open=session/${encodeURIComponent(target)}` : ""
  changeOver({ address, path })
}

/** Whether the computer at `url` answers at any address the app has of it. */
export async function answersSomewhere(url) {
  if (!hand("can").addresses) return (await whatAnswers(url)) === "kt"
  return Boolean((await handAndHear("reach", { computer: url }, "reached")).address)
}

export function useOtherAddress() {
  if (!hand("can").addresses) return
  // An address that closes meanwhile is asked for again at the next time.
  createVisibilityInterval(() => learn().catch(() => {}), LEARN_MS, { immediate: true }).start()

  const isLost = () => serverSilent.value || addressClosed.value
  const looking = createVisibilityInterval(
    async () => {
      const but = window.location.origin
      const { address, unpaired } = await handAndHear("reach", { but }, "reached")
      if (!isLost()) return
      const found = address
        ? { go: () => showAt(address), text: "appPlace.over" }
        : // The app takes the reload for a new start and says what it knows.
          unpaired && { go: () => reloadPage(), text: "appPlace.pairAgain" }
      if (found && !hasUnsent()) found.go()
      wayOn.value = found || null
    },
    LOOK_MS,
    { immediate: true },
  )
  watch(isLost, (lost) => {
    wayOn.value = null
    if (lost) looking.start()
    else looking.stop()
  })
}
