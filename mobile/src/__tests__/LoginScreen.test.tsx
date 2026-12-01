/** LoginScreen tests: rendering, validation and submission. */
import { render, userEvent, waitFor } from "@testing-library/react-native";
import { ApiRequestError } from "../api/client";
import { LoginScreen } from "../screens/auth/LoginScreen";
import { ThemeProvider } from "../theme/ThemeProvider";
import type { LoginNavigationProp } from "../navigation/types";

const mockLogin = jest.fn();

jest.mock("../stores/authStore", () => ({
  useAuthStore: (selector: (state: { login: jest.Mock }) => unknown) =>
    selector({ login: mockLogin }),
}));

const navigation = {
  navigate: jest.fn(),
} as unknown as LoginNavigationProp;

async function renderLogin() {
  // RNTL v14 render is async.
  return render(
    <ThemeProvider>
      <LoginScreen navigation={navigation} />
    </ThemeProvider>,
  );
}

describe("LoginScreen", () => {
  beforeEach(() => {
    mockLogin.mockReset();
    jest.mocked(navigation.navigate).mockReset();
  });

  it("renders the French login form", async () => {
    const { getByText, getByLabelText, getByRole } = await renderLogin();
    expect(getByText("Connexion")).toBeOnTheScreen();
    expect(getByLabelText("Adresse e-mail")).toBeOnTheScreen();
    expect(getByLabelText("Mot de passe")).toBeOnTheScreen();
    expect(getByRole("button", { name: "Se connecter" })).toBeOnTheScreen();
  });

  it("shows French validation errors on empty submission", async () => {
    const user = userEvent.setup();
    const { getByText, getByRole } = await renderLogin();

    await user.press(getByRole("button", { name: "Se connecter" }));

    await waitFor(() => {
      expect(getByText("Adresse e-mail invalide")).toBeOnTheScreen();
      expect(getByText("Le mot de passe est requis")).toBeOnTheScreen();
    });
    expect(mockLogin).not.toHaveBeenCalled();
  });

  it("submits valid credentials to the auth store", async () => {
    mockLogin.mockResolvedValueOnce(undefined);
    const user = userEvent.setup();
    const { getByLabelText, getByRole } = await renderLogin();

    await user.type(getByLabelText("Adresse e-mail"), "claire@example.tn");
    await user.type(getByLabelText("Mot de passe"), "MonMotDePasse123");
    await user.press(getByRole("button", { name: "Se connecter" }));

    await waitFor(() => {
      expect(mockLogin).toHaveBeenCalledWith("claire@example.tn", "MonMotDePasse123");
    });
  });

  it("displays a French error banner when login fails", async () => {
    mockLogin.mockRejectedValueOnce(
      new ApiRequestError(401, "invalid_credentials", "Invalid email or password."),
    );
    const user = userEvent.setup();
    const { getByText, getByLabelText, getByRole } = await renderLogin();

    await user.type(getByLabelText("Adresse e-mail"), "claire@example.tn");
    await user.type(getByLabelText("Mot de passe"), "MonMotDePasse123");
    await user.press(getByRole("button", { name: "Se connecter" }));

    await waitFor(() => {
      expect(getByText("E-mail ou mot de passe incorrect.")).toBeOnTheScreen();
    });
  });

  it("navigates to the register screen", async () => {
    const user = userEvent.setup();
    const { getByRole } = await renderLogin();
    await user.press(getByRole("link", { name: "Créer un compte" }));
    expect(navigation.navigate).toHaveBeenCalledWith("Register");
  });
});
