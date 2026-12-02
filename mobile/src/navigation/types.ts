/** Navigation types for the root stacks. */
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

export type AuthStackParamList = {
  Login: undefined;
  Register: undefined;
};

export type AppStackParamList = {
  Home: undefined;
  Transactions: undefined;
  /** `transactionId` present means edit mode; absent means creation. */
  TransactionForm: { transactionId?: string } | undefined;
  Budgets: undefined;
  /** `budgetId` means edit mode; `month` seeds the create-form month stepper. */
  BudgetForm: { budgetId?: string; month?: string } | undefined;
};

/** Navigation-only prop types (screens stay unit-testable without route props). */
export type LoginNavigationProp = NativeStackScreenProps<AuthStackParamList, "Login">["navigation"];
export type RegisterNavigationProp = NativeStackScreenProps<
  AuthStackParamList,
  "Register"
>["navigation"];
export type HomeNavigationProp = NativeStackScreenProps<AppStackParamList, "Home">["navigation"];
export type TransactionsNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "Transactions"
>["navigation"];
export type TransactionFormScreenProps = NativeStackScreenProps<
  AppStackParamList,
  "TransactionForm"
>;
export type BudgetsNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "Budgets"
>["navigation"];
export type BudgetFormScreenProps = NativeStackScreenProps<AppStackParamList, "BudgetForm">;
