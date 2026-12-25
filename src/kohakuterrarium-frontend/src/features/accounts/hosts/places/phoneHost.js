/** The KT of this phone, for the list of places that a computer's page shows in the app. */

import { appPlace, onThisPhone } from "@/platform/device/phoneApp"
import { useI18n } from "@/platform/i18n/i18n"

export const PHONE = "this-phone"

/** Whether `host` is the KT of this phone, seen from there or from a computer. */
export const isPhone = (host) => host.id === PHONE || (host.id === null && onThisPhone())

/** It has no saved login here; that it answers is not known until it is chosen. */
export function phoneHost() {
  const { t } = useI18n()
  const name = t("appPlace.thisPhone")
  return { id: PHONE, name, url: appPlace().phone, answer: { status: "rests" } }
}
