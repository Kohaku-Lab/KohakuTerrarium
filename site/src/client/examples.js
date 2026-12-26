import '../figures/figure.css'
import '../graph/world.css'
import '../styles/site.css'
import '../styles/examples.css'
import { contents } from './contents.js'
import { stage } from './examples/stage.js'

document.querySelectorAll('.show').forEach(stage)
contents(document.getElementById('contents'))
