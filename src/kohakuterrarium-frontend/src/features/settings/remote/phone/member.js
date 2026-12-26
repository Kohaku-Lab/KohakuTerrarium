/** This phone as a machine of the computer whose page the app shows (`Member.java`). */

import { onBeforeUnmount, onMounted, ref } from "vue"

import { useClusterStore } from "@/state/machines/cluster"
import { appPlace, onThisPhone } from "@/platform/device/phoneApp"
import { hand } from "@/platform/device/phoneHands"

const LOOK_MS = 1500

/** One word for a host, as a machine is called in a command. */
const oneWord = (name) => name.trim().replace(/[^\p{L}\p{N}._-]+/gu, "-") || "phone"

/** A name that no connected machine has: the host refuses a second one. */
function freeName(name) {
  const taken = new Set(useClusterStore().sites.map((site) => site.nodeId))
  let free = name
  for (let n = 2; taken.has(free); n++) free = `${name}-${n}`
  return free
}

/** Whether the app can do it, for the page of a computer. */
export const mayBeMember = () => Boolean(hand("can").member) && !onThisPhone()

/** What the app says of it, looked at again and again while a component shows it. */
export function useMember() {
  const told = ref(hand("member"))
  const look = () => (told.value = hand("member"))
  let timer = 0
  onMounted(() => (timer = setInterval(look, LOOK_MS)))
  onBeforeUnmount(() => clearInterval(timer))

  return {
    told,
    /** Be a machine of the host at `address`, which `token` lets in. */
    begin({ address, token }) {
      const name = freeName(oneWord(told.value.name))
      hand("memberOn", { host: address, token, name, called: appPlace().name })
      look()
    },
    end() {
      hand("memberOff")
      look()
    },
  }
}
