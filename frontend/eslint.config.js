import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'

export default [
  { ignores: ['dist', '.vite'] },
  {
    files: ['**/*.{js,jsx}'],
    languageOptions: {
      ecmaVersion: 2022,
      globals: { ...globals.browser },
      parserOptions: { ecmaFeatures: { jsx: true }, sourceType: 'module' },
    },
    plugins: {
      'react-hooks': reactHooks,
      'react-refresh': reactRefresh,
    },
    rules: {
      ...js.configs.recommended.rules,
      ...reactHooks.configs.recommended.rules,
      // Les composants sont importes par JSX : sans cette regle, ESLint les
      // croirait inutilises.
      'no-unused-vars': ['error', { varsIgnorePattern: '^[A-Z_]' }],
      'react-refresh/only-export-components': ['warn', { allowConstantExport: true }],
      // Typographie francaise : espace insecable avant « : », voulue dans
      // le texte affiche, interdite partout ailleurs.
      'no-irregular-whitespace': ['error', { skipJSXText: true }],
    },
  },
  {
    // Les fichiers de configuration s'executent sous Node, pas dans le navigateur.
    files: ['*.config.js'],
    languageOptions: { globals: { ...globals.node } },
  },
  {
    // Les tests tournent sous Vitest, dans jsdom, avec ses globales.
    files: ['**/*.test.{js,jsx}', 'src/test/**'],
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
  },
]
