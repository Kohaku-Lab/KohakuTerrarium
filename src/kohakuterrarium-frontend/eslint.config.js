import pluginVue from "eslint-plugin-vue"
import vuePrettier from "@vue/eslint-config-prettier"

export default [
  ...pluginVue.configs["flat/recommended"],
  vuePrettier,
  {
    rules: {
      // Allow component names of one word (e.g. Dock)
      "vue/multi-word-component-names": "off",
      // Don't require explicit emit declarations in <script setup>
      "vue/require-explicit-emits": "off",
      // Relax prop types requirement
      "vue/require-prop-types": "off",
      // Allow v-html (we use it carefully)
      "vue/no-v-html": "warn",
      // The type `password` is for people who sign in to KT; a browser offers to save it.
      "vue/no-restricted-syntax": [
        "error",
        ...[
          "VAttribute[key.name='type'] > VLiteral[value='password']",
          "VAttribute[key.argument.name='type'] Literal[value='password']",
          "VAttribute[key.name='show-password']",
        ].map((selector) => ({
          selector,
          message: "Use design/settings/SecretInput.vue for a key, a token or a login.",
        })),
      ],
    },
  },
  {
    files: ["src/features/accounts/{account,admin,auth,people}/**"],
    rules: { "vue/no-restricted-syntax": "off" },
  },
]
