/** Jest configuration for the FinSight mobile app (jest-expo preset). */
module.exports = {
  preset: "jest-expo",
  setupFiles: ["./jest.setup.ts"],
  transformIgnorePatterns: [
    "node_modules/(?!((jest-)?react-native|@react-native(-community)?|expo(nent)?|@expo(nent)?/.*|@expo-google-fonts/.*|react-navigation|@react-navigation/.*|react-native-gifted-charts|react-native-svg|react-native-linear-gradient|react-native-screens|react-native-safe-area-context|react-native-webview|@tanstack/.*|zustand))",
  ],
  collectCoverageFrom: ["src/**/*.{ts,tsx}"],
};
