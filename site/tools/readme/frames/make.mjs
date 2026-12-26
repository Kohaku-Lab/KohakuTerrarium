/** Writes the framework picture: node tools/readme/frames/make.mjs OUTPUT */
import fs from 'node:fs'
import path from 'node:path'
import { layers } from './layers.mjs'

const out = process.argv[2]
fs.mkdirSync(out, { recursive: true })
for (const form of ['wide', 'tall'])
  for (const theme of ['dark', 'light'])
    for (const lang of ['en', 'zh', 'zh-CN']) fs.writeFileSync(path.join(out, `layers-${form}-${theme}-${lang}.svg`), layers({ theme, lang, tall: form === 'tall' }))
