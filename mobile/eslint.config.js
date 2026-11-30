// ESLint 9 flat configuration based on the official Expo preset.
const expoConfig = require("eslint-config-expo/flat");

module.exports = [
  ...(Array.isArray(expoConfig) ? expoConfig : [expoConfig]),
  {
    ignores: ["node_modules/", "coverage/", "dist/", ".expo/"],
  },
  {
    files: ["**/*.{ts,tsx}"],
    rules: {
      // Keep types strict: no `any` (project quality bar).
      "@typescript-eslint/no-explicit-any": "error",
    },
  },
];
