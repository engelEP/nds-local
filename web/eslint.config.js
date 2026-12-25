import js from '@eslint/js'
import reactHooks from 'eslint-plugin-react-hooks'
import globals from 'globals'
import tseslint from 'typescript-eslint'

const features = ['games', 'server']

export default tseslint.config(
  { ignores: ['dist'] },
  js.configs.recommended,
  tseslint.configs.strict,
  reactHooks.configs.flat.recommended,
  { languageOptions: { globals: globals.browser } },
  // Features never import each other.
  ...features.map((feature) => ({
    files: [`src/features/${feature}/**`],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: features
            .filter((other) => other !== feature)
            .flatMap((other) => [`@/features/${other}/*`, `../${other}/*`]),
        },
      ],
    },
  })),
  // Addresses come from shared/lib/paths.
  {
    files: ['src/**/*.tsx'],
    ignores: ['src/**/*.test.tsx'],
    rules: {
      'no-restricted-syntax': [
        'error',
        ...[
          "JSXAttribute[name.name='to'] > Literal",
          "JSXAttribute[name.name='to'] > JSXExpressionContainer > :matches(Literal, TemplateLiteral)",
          "CallExpression[callee.name='navigate'] > :matches(Literal, TemplateLiteral):first-child",
        ].map((selector) => ({ selector, message: 'Use a builder from @/shared/lib/paths.' })),
      ],
    },
  },
)
