/** Jest configuration for the FinSight mobile app (jest-expo preset). */
module.exports = {
  preset: "jest-expo",
  setupFiles: ["./jest.setup.ts"],
  transformIgnorePatterns: [
    "node_modules/(?!((jest-)?react-native|@react-native(-community)?|expo(nent)?|@expo(nent)?/.*|@expo-google-fonts/.*|react-navigation|@react-navigation/.*|react-native-gifted-charts|react-native-svg|react-native-linear-gradient|react-native-screens|react-native-safe-area-context|react-native-webview|@tanstack/.*|zustand))",
  ],
  collectCoverageFrom: ["src/**/*.{ts,tsx}"],
  // jest-expo leaves a lingering (non-test) handle that keeps the worker
  // alive after the run; --detectOpenHandles reports nothing actionable.
  // Force the exit so CI (npm test) terminates deterministically.
  forceExit: true,
};
