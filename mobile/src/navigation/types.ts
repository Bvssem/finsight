/** Navigation types for the root stack, main tabs and auth stack. */
import type { BottomTabScreenProps } from "@react-navigation/bottom-tabs";
import type { CompositeScreenProps } from "@react-navigation/native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

export type AuthStackParamList = {
  Login: undefined;
  Register: undefined;
};

/** Bottom tabs shown once authenticated. */
export type MainTabsParamList = {
  Home: undefined;
  Transactions: undefined;
  Accounts: undefined;
  Budgets: undefined;
  Settings: undefined;
};

export type AppStackParamList = {
  MainTabs: undefined;
  Transactions: undefined;
  /** `transactionId` present means edit mode; absent means creation. */
  TransactionForm: { transactionId?: string } | undefined;
  Budgets: undefined;
  /** `budgetId` means edit mode; `month` seeds the create-form month stepper. */
  BudgetForm: { budgetId?: string; month?: string } | undefined;
  /** `accountId` means edit mode. */
  AccountForm: { accountId?: string } | undefined;
  Entities: undefined;
  /** CSV/Excel import history + rollback (Sprint 5). */
  Imports: undefined;
  /** Bank connections: link, sync, unlink (Sprint 5). */
  Bank: undefined;
  /** Receipt OCR: upload, scan, attach (Sprint 6). */
  Receipts: undefined;
  /** Monthly expense report: JSON + PDF export (Sprint 6). */
  Reports: undefined;
  /** Expense reports / notes de frais: list, form, detail (Phase 7). */
  ExpenseReports: undefined;
  /** `reportId` means edit mode (a rejected report reopens as a draft). */
  ExpenseReportForm: { reportId?: string } | undefined;
  ExpenseReportDetail: { reportId: string };
  /** Accounting statements: bilan, résultat, TVA + Excel exports (Sprint 7). */
  Accounting: undefined;
  /** Double-entry journal (Sprint 7). */
  Journal: undefined;
  /** Fixed assets with depreciation (Sprint 7). */
  AssetsScreen: undefined;
  /** Notification center: budget alerts + preferences (Sprint 8). */
  Notifications: undefined;
  /** Branch / ATM locator around the user (Sprint 8). */
  Branches: undefined;
  /** Branch / ATM map — same locator results drawn on a map (Phase 5). */
  BranchMap: undefined;
  /** Expenses map — geolocated expenses on Leaflet/OpenStreetMap (Task 10). */
  ExpensesMap: undefined;
  /** ML insights: anomalies, recommendations, auto-labeling (Phase 4). */
  Insights: undefined;
  /** Financial assistant: structured questions in a chat (Task 8). */
  Assistant: undefined;
  /** Admin console: stats, users, audit (Sprint 8, admin role). */
  Admin: undefined;
};

/** Navigation-only prop types (screens stay unit-testable without route props). */
export type LoginNavigationProp = NativeStackScreenProps<AuthStackParamList, "Login">["navigation"];
export type RegisterNavigationProp = NativeStackScreenProps<
  AuthStackParamList,
  "Register"
>["navigation"];

/** A tab screen can navigate within the tabs AND push stack screens. */
type TabAndStack<Route extends keyof MainTabsParamList> = CompositeScreenProps<
  BottomTabScreenProps<MainTabsParamList, Route>,
  NativeStackScreenProps<AppStackParamList>
>["navigation"];

export type HomeNavigationProp = TabAndStack<"Home">;
export type TransactionsNavigationProp = TabAndStack<"Transactions">;
export type BudgetsNavigationProp = TabAndStack<"Budgets">;
export type AccountsNavigationProp = TabAndStack<"Accounts">;
export type SettingsNavigationProp = TabAndStack<"Settings">;
export type EntitiesNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "Entities"
>["navigation"];
export type ImportsNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "Imports"
>["navigation"];
export type BankNavigationProp = NativeStackScreenProps<AppStackParamList, "Bank">["navigation"];
export type ReceiptsNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "Receipts"
>["navigation"];
export type ReportsNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "Reports"
>["navigation"];

export type ExpenseReportsNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "ExpenseReports"
>["navigation"];

export type ExpenseReportFormScreenProps = NativeStackScreenProps<
  AppStackParamList,
  "ExpenseReportForm"
>;

export type ExpenseReportDetailScreenProps = NativeStackScreenProps<
  AppStackParamList,
  "ExpenseReportDetail"
>;
export type AccountingNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "Accounting"
>["navigation"];
export type JournalNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "Journal"
>["navigation"];
export type AssetsNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "AssetsScreen"
>["navigation"];

export type NotificationsNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "Notifications"
>["navigation"];

export type BranchesNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "Branches"
>["navigation"];

export type BranchMapNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "BranchMap"
>["navigation"];

export type ExpensesMapNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "ExpensesMap"
>["navigation"];

export type InsightsNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "Insights"
>["navigation"];

export type AssistantNavigationProp = NativeStackScreenProps<
  AppStackParamList,
  "Assistant"
>["navigation"];

export type AdminNavigationProp = NativeStackScreenProps<AppStackParamList, "Admin">["navigation"];

export type TransactionFormScreenProps = NativeStackScreenProps<
  AppStackParamList,
  "TransactionForm"
>;
export type BudgetFormScreenProps = NativeStackScreenProps<AppStackParamList, "BudgetForm">;
export type AccountFormScreenProps = NativeStackScreenProps<AppStackParamList, "AccountForm">;
