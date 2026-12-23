import '../../../art/creatures/creatures.css'
import '../graph/world.css'
import '../styles/site.css'
import '../styles/home.css'
import { birth } from './home/birth.js'
import { family } from './home/family.js'
import { hero } from './home/hero.js'
import { key } from './home/key.js'
import { shelf } from './home/shelf.js'

const part = (id) => document.getElementById(id)

hero(part('stage'), part('scenes'), part('toy'))
key(part('key'))
shelf(document.querySelector('.teams'))
family(part('family'))
birth(part('birth'))
