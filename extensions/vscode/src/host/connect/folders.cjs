/** Where KT keeps its files on this computer. */

const os = require('node:os')
const path = require('node:path')

/** The folder with the settings and sessions of KT. */
const configFolder = (env = process.env) => env.KT_CONFIG_DIR || path.join(os.homedir(), '.kohakuterrarium')

/** The folder in which a server in the background leaves its address and log. */
const runFolder = (env = process.env) => env.KT_SERVER_RUN_DIR || path.join(configFolder(env), 'run')

module.exports = { configFolder, runFolder }
