import { build } from './pages/build.mjs'
import { download } from './pages/download.mjs'
import { examples } from './pages/examples.mjs'
import { home } from './pages/home.mjs'
import { missing } from './pages/missing.mjs'
import { session } from './pages/session.mjs'

/** Every page of the site around the docs, in every language. */
export default ({ locales, asset }) => locales.flatMap(({ code }) => [home, examples, session, build, download, missing].map((page) => ({ locale: code, ...page({ code, asset }) })))
