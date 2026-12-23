/** Writes the framework pictures: node tools/readme/frames/make.mjs OUTPUT */
import fs from 'node:fs'
import path from 'node:path'
import { columns } from './columns.mjs'
import { layers } from './layers.mjs'

const out = process.argv[2]
fs.mkdirSync(out, { recursive: true })
for (const [name, draw] of Object.entries({ columns, layers }))
  for (const form of ['wide', 'tall'])
    for (const theme of ['dark', 'light'])
      for (const lang of ['en', 'zh', 'zh-CN']) fs.writeFileSync(path.join(out, `${name}-${form}-${theme}-${lang}.svg`), draw({ theme, lang, tall: form === 'tall' }))
