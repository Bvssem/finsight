/** Navigation types for the root stacks. */
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

export type AuthStackParamList = {
  Login: undefined;
  Register: undefined;
};

export type AppStackParamList = {
  Home: undefined;
};

/** Navigation-only prop types (screens stay unit-testable without route props). */
export type LoginNavigationProp = NativeStackScreenProps<AuthStackParamList, "Login">["navigation"];
export type RegisterNavigationProp = NativeStackScreenProps<
  AuthStackParamList,
  "Register"
>["navigation"];
