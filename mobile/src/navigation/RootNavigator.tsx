/** Root navigator: switches between auth and app stacks based on session state. */
import { DarkTheme, DefaultTheme, NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { useEffect } from "react";
import { ActivityIndicator, StyleSheet, Text, View } from "react-native";
import { useTheme } from "../theme/ThemeProvider";
import { useAuthStore } from "../stores/authStore";
import { LoginScreen } from "../screens/auth/LoginScreen";
import { RegisterScreen } from "../screens/auth/RegisterScreen";
import { HomeScreen } from "../screens/HomeScreen";
import { TransactionsScreen } from "../screens/transactions/TransactionsScreen";
import { TransactionFormScreen } from "../screens/transactions/TransactionFormScreen";
import { BudgetsScreen } from "../screens/budgets/BudgetsScreen";
import { BudgetFormScreen } from "../screens/budgets/BudgetFormScreen";
import type { AppStackParamList, AuthStackParamList } from "./types";

const AuthStack = createNativeStackNavigator<AuthStackParamList>();
const AppStack = createNativeStackNavigator<AppStackParamList>();

function AuthNavigator() {
  return (
    <AuthStack.Navigator screenOptions={{ headerShown: false }}>
      <AuthStack.Screen name="Login" component={LoginScreen} />
      <AuthStack.Screen name="Register" component={RegisterScreen} />
    </AuthStack.Navigator>
  );
}

function AppNavigator() {
  return (
    <AppStack.Navigator>
      <AppStack.Screen name="Home" component={HomeScreen} options={{ title: "Tableau de bord" }} />
      <AppStack.Screen
        name="Transactions"
        component={TransactionsScreen}
        options={{ title: "Transactions" }}
      />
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
      <AppStack.Screen name="Budgets" component={BudgetsScreen} options={{ title: "Budgets" }} />
      <AppStack.Screen
        name="BudgetForm"
        component={BudgetFormScreen}
        options={({ route }) => ({
          title: route.params?.budgetId !== undefined ? "Modifier le budget" : "Ajouter un budget",
        })}
      />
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
