/** Adds the English texts of Gems; import it where a lazily loaded part shows them. */

import english from "virtual:kt-texts/gems/en"

import { messages } from "@/platform/i18n/locales"

Object.assign(messages.en, english)
