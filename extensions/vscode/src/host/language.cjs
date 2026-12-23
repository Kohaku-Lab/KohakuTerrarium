/** The language of VS Code, which the webviews and the answers of KT follow. */
function hostLanguage() {
  try {
    const vscode = require('vscode')
    return vscode?.env?.language || 'en'
  } catch {
    // Tests run without the vscode module.
    return 'en'
  }
}

module.exports = { hostLanguage }
