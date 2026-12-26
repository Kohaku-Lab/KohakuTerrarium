import { strip } from './coming.mjs'
import { NEWS } from './menu.mjs'
import { download } from './pages/download.mjs'
import { examples } from './pages/examples.mjs'
import { home } from './pages/home.mjs'
import { missing } from './pages/missing.mjs'
import { session } from './pages/session.mjs'
import { whatsNew } from './pages/whats-new.mjs'

const PAGES = [home, examples, session, download, missing]

/** Every page of the site around the docs, in every language that has it. */
export default ({ locales, asset }) => locales.flatMap(({ code }) => [...PAGES, ...(NEWS.codes.includes(code) ? [whatsNew] : [])].map((make) => {
  const page = make({ code, asset })
  return { locale: code, ...page, html: strip(code) + page.html }
}))
