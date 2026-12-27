/** Root navigator: auth stack or (main tabs + modal forms) by session state. */
import { DarkTheme, DefaultTheme, NavigationContainer } from "@react-navigation/native";
import { createBottomTabNavigator } from "@react-navigation/bottom-tabs";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { useEffect } from "react";
import { ActivityIndicator, AppState, StyleSheet, Text, View } from "react-native";
import { useTheme } from "../theme/ThemeProvider";
import { useAuthStore } from "../stores/authStore";
import { LoginScreen } from "../screens/auth/LoginScreen";
import { RegisterScreen } from "../screens/auth/RegisterScreen";
import { HomeScreen } from "../screens/HomeScreen";
import { TransactionsScreen } from "../screens/transactions/TransactionsScreen";
import { TransactionFormScreen } from "../screens/transactions/TransactionFormScreen";
import { BudgetsScreen } from "../screens/budgets/BudgetsScreen";
import { BudgetFormScreen } from "../screens/budgets/BudgetFormScreen";
import { AccountsScreen } from "../screens/accounts/AccountsScreen";
import { AccountFormScreen } from "../screens/accounts/AccountFormScreen";
import { EntitiesScreen } from "../screens/entities/EntitiesScreen";
import { ImportsScreen } from "../screens/imports/ImportsScreen";
import { BankScreen } from "../screens/bank/BankScreen";
import { ReceiptsScreen } from "../screens/receipts/ReceiptsScreen";
import { ReportsScreen } from "../screens/reports/ReportsScreen";
import { ExpenseReportsScreen } from "../screens/expenseReports/ExpenseReportsScreen";
import { ExpenseReportFormScreen } from "../screens/expenseReports/ExpenseReportFormScreen";
import { ExpenseReportDetailScreen } from "../screens/expenseReports/ExpenseReportDetailScreen";
import { AccountingScreen } from "../screens/accounting/AccountingScreen";
import { JournalScreen } from "../screens/journal/JournalScreen";
import { AssetsScreen } from "../screens/assets/AssetsScreen";
import { SettingsScreen } from "../screens/settings/SettingsScreen";
import { NotificationsScreen } from "../screens/notifications/NotificationsScreen";
import { BranchesScreen } from "../screens/branches/BranchesScreen";
import { BranchMapScreen } from "../screens/branches/BranchMapScreen";
import { ExpensesMapScreen } from "../screens/expenses/ExpensesMapScreen";
import { AdminScreen } from "../screens/admin/AdminScreen";
import { InsightsScreen } from "../screens/insights/InsightsScreen";
import { AssistantScreen } from "../screens/assistant/AssistantScreen";
import { getOutboxStorage } from "../offline/sqliteOutbox";
import { Outbox } from "../offline/outbox";
import { flushOutbox } from "../offline/syncWorker";
import { t } from "../i18n/fr";
import type { AppStackParamList, AuthStackParamList, MainTabsParamList } from "./types";

const AuthStack = createNativeStackNavigator<AuthStackParamList>();
const AppStack = createNativeStackNavigator<AppStackParamList>();
const MainTabs = createBottomTabNavigator<MainTabsParamList>();

function AuthNavigator() {
  return (
    <AuthStack.Navigator screenOptions={{ headerShown: false }}>
      <AuthStack.Screen name="Login" component={LoginScreen} />
      <AuthStack.Screen name="Register" component={RegisterScreen} />
    </AuthStack.Navigator>
  );
}

function TabsNavigator() {
  return (
    <MainTabs.Navigator screenOptions={{ headerShown: false }}>
      <MainTabs.Screen name="Home" component={HomeScreen} />
      <MainTabs.Screen name="Transactions" component={TransactionsScreen} />
      <MainTabs.Screen name="Accounts" component={AccountsScreen} />
      <MainTabs.Screen name="Budgets" component={BudgetsScreen} />
      <MainTabs.Screen name="Settings" component={SettingsScreen} />
    </MainTabs.Navigator>
  );
}

function AppNavigator() {
  return (
    <AppStack.Navigator>
      <AppStack.Screen name="MainTabs" component={TabsNavigator} options={{ headerShown: false }} />
      <AppStack.Screen
        name="TransactionForm"
        component={TransactionFormScreen}
        options={({ route }) => ({
          title:
            route.params?.transactionId !== undefined
              ? "Modifier la transaction"
              : "Ajouter une transaction",
        })}
      />
      <AppStack.Screen
        name="BudgetForm"
        component={BudgetFormScreen}
        options={({ route }) => ({
          title: route.params?.budgetId !== undefined ? "Modifier le budget" : "Ajouter un budget",
        })}
      />
      <AppStack.Screen
        name="AccountForm"
        component={AccountFormScreen}
        options={({ route }) => ({
          title: route.params?.accountId !== undefined ? "Modifier le compte" : "Ajouter un compte",
        })}
      />
      <AppStack.Screen
        name="Entities"
        component={EntitiesScreen}
        options={{ title: t("entities.title") }}
      />
      <AppStack.Screen
        name="Imports"
        component={ImportsScreen}
        options={{ title: t("imports.title") }}
      />
      <AppStack.Screen name="Bank" component={BankScreen} options={{ title: t("bank.title") }} />
      <AppStack.Screen
        name="Receipts"
        component={ReceiptsScreen}
        options={{ title: t("receipts.title") }}
      />
      <AppStack.Screen
        name="Reports"
        component={ReportsScreen}
        options={{ title: t("reports.title") }}
      />
      <AppStack.Screen
        name="ExpenseReports"
        component={ExpenseReportsScreen}
        options={{ title: t("expenseReports.title") }}
      />
      <AppStack.Screen
        name="ExpenseReportForm"
        component={ExpenseReportFormScreen}
        options={({ route }) => ({
          title:
            route.params?.reportId !== undefined
              ? t("expenseReportForm.title.edit")
              : t("expenseReportForm.title.create"),
        })}
      />
      <AppStack.Screen
        name="ExpenseReportDetail"
        component={ExpenseReportDetailScreen}
        options={{ title: t("expenseReports.title") }}
      />
      <AppStack.Screen
        name="Accounting"
        component={AccountingScreen}
        options={{ title: t("accounting.title") }}
      />
      <AppStack.Screen
        name="Journal"
        component={JournalScreen}
        options={{ title: t("journal.title") }}
      />
      <AppStack.Screen
        name="AssetsScreen"
        component={AssetsScreen}
        options={{ title: t("assets.title") }}
      />
      <AppStack.Screen
        name="Notifications"
        component={NotificationsScreen}
        options={{ title: t("notifications.title") }}
      />
      <AppStack.Screen
        name="Branches"
        component={BranchesScreen}
        options={{ title: t("branches.title") }}
      />
      <AppStack.Screen
        name="BranchMap"
        component={BranchMapScreen}
        options={{ title: t("branches.map.title") }}
      />
      <AppStack.Screen
        name="ExpensesMap"
        component={ExpensesMapScreen}
        options={{ title: t("expensesMap.title") }}
      />
      <AppStack.Screen
        name="Insights"
        component={InsightsScreen}
        options={{ title: t("insights.title") }}
      />
      <AppStack.Screen
        name="Assistant"
        component={AssistantScreen}
        options={{ title: t("assistant.title") }}
      />
      <AppStack.Screen name="Admin" component={AdminScreen} options={{ title: t("admin.title") }} />
    </AppStack.Navigator>
  );
}

export function RootNavigator() {
  const status = useAuthStore((state) => state.status);
  const bootstrap = useAuthStore((state) => state.bootstrap);
  const { colors, scheme } = useTheme();

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  // Offline outbox: flush queued mutations whenever the app is opened or
  // comes back to the foreground (Sprint 8).
  useEffect(() => {
    if (status !== "authenticated") return;
    const outbox = new Outbox(getOutboxStorage());
    const flush = () => void flushOutbox(outbox).catch(() => undefined);
    flush();
    const subscription = AppState.addEventListener("change", (state) => {
      if (state === "active") flush();
    });
    return () => subscription.remove();
  }, [status]);

  const navigationTheme =
    scheme === "dark"
      ? {
          ...DarkTheme,
          colors: {
            ...DarkTheme.colors,
            primary: colors.primary,
            background: colors.background,
            card: colors.surface,
            text: colors.text,
          },
        }
      : {
          ...DefaultTheme,
          colors: {
            ...DefaultTheme.colors,
            primary: colors.primary,
            background: colors.background,
            card: colors.surface,
            text: colors.text,
          },
        };

  return (
    <NavigationContainer theme={navigationTheme}>
      {status === "loading" ? (
        <SplashScreen />
      ) : status === "authenticated" ? (
        <AppNavigator />
      ) : (
        <AuthNavigator />
      )}
    </NavigationContainer>
  );
}

function SplashScreen() {
  const { colors } = useTheme();
  return (
    <View style={[styles.container, { backgroundColor: colors.background }]}>
      <Text style={[styles.title, { color: colors.primary }]}>FinSight</Text>
      <ActivityIndicator color={colors.primary} />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, alignItems: "center", justifyContent: "center", gap: 16 },
  title: { fontSize: 28, fontWeight: "700" },
});
