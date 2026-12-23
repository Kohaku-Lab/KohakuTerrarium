/** Adds the English texts of the Studio app; import it where a lazily loaded part shows them. */

import english from "virtual:kt-texts/studio/en"

import { messages } from "@/platform/i18n/locales"

Object.assign(messages.en, english)
