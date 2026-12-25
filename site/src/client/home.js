import '../figures/figure.css'
import '../graph/world.css'
import '../styles/site.css'
import '../styles/code.css'
import '../styles/home.css'
import '../styles/views.css'
import { birth } from './home/birth.js'
import { family } from './home/family.js'
import { hero } from './home/hero.js'
import { shelf } from './home/shelf.js'
import { screens } from './screens/screens.js'

const part = (id) => document.getElementById(id)

hero(part('stage'), part('scenes'), part('toy'), part('key'))
shelf(document.querySelector('.teams'))
family(part('family'))
birth(part('birth'))
screens()
