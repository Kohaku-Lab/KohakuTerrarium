/** Goes where something outside KT leads: a notification, the widget, a tag, a share. */

import { ElMessage } from "element-plus"
import { ref } from "vue"

import { validateAttachments } from "@/features/chat/composer/chatAttachments"
import { fitPicture, isPictureOver } from "@/features/chat/message/given/pictureFit"
import { openPlace, placeOf } from "@/features/places/places"
import { openTalk } from "@/features/places/talk"
import { leaveFirstMessage } from "@/state/newSession/firstMessage"
import { hand, onHand } from "@/platform/device/phoneHands"
import { translate } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"

const WRITE = "write"

/** What looks for a conversation, `{text, attachments}`, until `ToWhom` has one; null for nothing. */
export const looking = ref(null)

const say = (key, params) => translate(useLocaleStore().current || "en", key, params)

/** The files that another app shared, as the message box takes them. */
async function read({ id, text = "", files = [], missing = 0 }) {
  const got = await Promise.all(
    files.map(async ({ name, type }, at) => {
      const answer = await fetch(`/kt-given/${id}/${at}`)
      return answer.ok ? new File([await answer.blob()], name, { type }) : null
    }),
  )
  const whole = got.filter(Boolean)
  const fitted = whole.map((file) => (isPictureOver(file) ? fitPicture(file) : file))
  const { attachments, errors } = validateAttachments(await Promise.all(fitted))
  hand("taken", { id })
  const lost = missing + files.length - whole.length + errors.length
  if (lost) ElMessage.warning(say("atHand.lost", { n: lost }))
  return { text, attachments }
}

/** Put `given` into the message box of a conversation that runs; the user sends it. */
export const leaveIn = (id, given) => leaveFirstMessage(id, { ...given, send: false })

/** Open the conversation `place` with `given` in its box. */
async function bring(place, given) {
  const [kind, name] = place
  const open = (id) => openPlace(["session", id])
  if (kind === "talk") {
    const id = await openTalk(name, open)
    if (id) return leaveIn(id, given)
  } else if (kind === "session") {
    leaveIn(name, given)
    return open(name)
  }
  // Its session is gone: somebody else may have it.
  looking.value = given
}

async function go() {
  const { place = "", act = "", given } = hand("wanted")
  const there = place && placeOf(`/?open=${place.split("/").map(encodeURIComponent).join("/")}`)
  if (given) {
    const what = await read(given)
    // None of the files could be taken, and the user was told.
    if (!what.text && !what.attachments.length) return void (there && openPlace(there))
    if (there) await bring(there, what)
    else looking.value = what
  } else if (there) openPlace(there)
  else if (act === WRITE) looking.value = { text: "", attachments: [] }
}

/** Now, for what opened the app, and each time the app says so. */
export function followWanted() {
  const run = () => go().catch((error) => console.warn("Not opened from outside:", error))
  run()
  return onHand("wanted", run)
}
