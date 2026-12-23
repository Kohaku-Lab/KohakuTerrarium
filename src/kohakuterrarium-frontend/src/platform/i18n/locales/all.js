/** Every language of the app at once, for a host that ships one file. */

import texts from "virtual:kt-texts/app-all"

import { addLocale } from "./index"

for (const [locale, table] of Object.entries(texts)) addLocale(locale, table)
