import { download } from './pages/download.mjs'

/** Every page of the website around the docs, in every language. */
export default ({ locales }) => locales.flatMap((locale) => [download(locale)].map((page) => ({ locale: locale.code, ...page })))
