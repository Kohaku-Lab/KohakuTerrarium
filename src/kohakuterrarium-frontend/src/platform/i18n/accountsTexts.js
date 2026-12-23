/** Adds the English texts about accounts; import it where a lazily loaded part shows them. */

import english from "virtual:kt-texts/accounts/en"

import { messages } from "@/platform/i18n/locales"

Object.assign(messages.en, english)
