/**
 * Global Jest setup: mocks for modules that touch native APIs.
 * Tokens are stored with expo-secure-store — the mock keeps unit tests hermetic.
 */
jest.mock("expo-secure-store", () => ({
  getItemAsync: jest.fn(async (_key: string) => null),
  setItemAsync: jest.fn(async (_key: string, _value: string) => undefined),
  deleteItemAsync: jest.fn(async (_key: string) => undefined),
}));

jest.mock("expo-constants", () => ({
  default: {
    expoConfig: {
      extra: { apiUrl: "http://localhost:8000" },
    },
  },
  expoConfig: {
    extra: { apiUrl: "http://localhost:8000" },
  },
}));
