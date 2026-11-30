/**
 * French UI strings (the app UI is French; code and identifiers stay English).
 * `t()` is intentionally simple: typed keys, no runtime dependency.
 */
export const fr = {
  "common.appName": "FinSight",
  "common.tagline": "Analyse financière & comptabilité",
  "common.loading": "Chargement…",
  "common.error": "Une erreur est survenue",
  "common.retry": "Réessayer",
  "common.cancel": "Annuler",
  "common.save": "Enregistrer",
  "common.delete": "Supprimer",
  "common.edit": "Modifier",
  "common.close": "Fermer",
  "common.yes": "Oui",
  "common.no": "Non",

  "auth.login.title": "Connexion",
  "auth.login.subtitle": "Accédez à votre espace FinSight",
  "auth.login.emailLabel": "Adresse e-mail",
  "auth.login.passwordLabel": "Mot de passe",
  "auth.login.submit": "Se connecter",
  "auth.login.noAccount": "Pas encore de compte ?",
  "auth.login.goRegister": "Créer un compte",

  "auth.register.title": "Inscription",
  "auth.register.subtitle": "Créez votre compte FinSight",
  "auth.register.fullNameLabel": "Nom complet",
  "auth.register.emailLabel": "Adresse e-mail",
  "auth.register.passwordLabel": "Mot de passe",
  "auth.register.passwordHint": "12 caractères minimum, évitez les mots de passe courants",
  "auth.register.confirmLabel": "Confirmer le mot de passe",
  "auth.register.submit": "Créer mon compte",
  "auth.register.hasAccount": "Vous avez déjà un compte ?",
  "auth.register.goLogin": "Se connecter",

  "auth.validation.emailInvalid": "Adresse e-mail invalide",
  "auth.validation.emailRequired": "L'adresse e-mail est requise",
  "auth.validation.passwordRequired": "Le mot de passe est requis",
  "auth.validation.passwordTooShort": "Le mot de passe doit contenir au moins 12 caractères",
  "auth.validation.fullNameRequired": "Le nom complet est requis",
  "auth.validation.passwordMismatch": "Les mots de passe ne correspondent pas",

  "home.welcome": "Bonjour",
  "home.dashboardPlaceholder":
    "Votre tableau de bord analytique sera disponible au Sprint 3 (graphiques, tendances, filtres).",
  "home.logout": "Déconnexion",
  "home.logoutAll": "Fermer toutes les sessions",

  "errors.invalid_credentials": "E-mail ou mot de passe incorrect.",
  "errors.email_taken": "Un compte existe déjà avec cette adresse e-mail.",
  "errors.weak_password": "Mot de passe trop faible ou trop courant (12 caractères minimum).",
  "errors.account_locked": "Compte temporairement verrouillé après plusieurs échecs de connexion.",
  "errors.account_disabled": "Ce compte a été désactivé.",
  "errors.rate_limited": "Trop de tentatives. Patientez un instant avant de réessayer.",
  "errors.network_error": "Impossible de contacter le serveur. Vérifiez votre connexion.",
  "errors.unauthorized": "Session expirée. Veuillez vous reconnecter.",
  "errors.token_expired": "Session expirée. Veuillez vous reconnecter.",
  "errors.validation_error": "Données invalides. Vérifiez les champs saisis.",
  "errors.default": "Une erreur est survenue. Veuillez réessayer.",
} as const;

export type FrKey = keyof typeof fr;

export function t(key: FrKey): string {
  return fr[key];
}
