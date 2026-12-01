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
  "home.transactionsLink": "Mes transactions",
  "home.logout": "Déconnexion",
  "home.logoutAll": "Fermer toutes les sessions",

  "transactions.title": "Transactions",
  "transactions.filter.all": "Toutes",
  "transactions.filter.expense": "Dépenses",
  "transactions.filter.income": "Revenus",
  "transactions.add": "Ajouter",
  "transactions.loadMore": "Charger plus",
  "transactions.emptyTitle": "Aucune transaction",
  "transactions.emptyHint": "Ajoutez votre première dépense ou votre premier revenu.",
  "transactions.uncategorized": "Sans catégorie",

  "transactionForm.title.create": "Ajouter une transaction",
  "transactionForm.title.edit": "Modifier la transaction",
  "transactionForm.typeLabel": "Type",
  "transactionForm.expense": "Dépense",
  "transactionForm.income": "Revenu",
  "transactionForm.amountLabel": "Montant (TND)",
  "transactionForm.amountHint": "Jusqu'à 3 décimales, ex. 125,500",
  "transactionForm.categoryLabel": "Catégorie",
  "transactionForm.noCategory": "Sans catégorie",
  "transactionForm.noteLabel": "Note (optionnelle)",
  "transactionForm.dateLabel": "Date (JJ/MM/AAAA)",
  "transactionForm.submit.create": "Enregistrer la transaction",
  "transactionForm.submit.edit": "Enregistrer les modifications",
  "transactionForm.loadingTransaction": "Chargement de la transaction…",

  "transactionForm.validation.amountRequired": "Le montant est requis",
  "transactionForm.validation.amountInvalid": "Montant invalide (maximum 3 décimales)",
  "transactionForm.validation.amountTooLarge": "Le montant est trop élevé",
  "transactionForm.validation.dateInvalid": "Date invalide (JJ/MM/AAAA)",
  "transactionForm.validation.noteTooLong": "La note ne doit pas dépasser 500 caractères",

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
  "errors.not_found": "Élément introuvable.",
  "errors.invalid_id": "Identifiant invalide.",
  "errors.category_name_taken": "Une catégorie porte déjà ce nom.",
  "errors.category_in_use": "Cette catégorie est utilisée par des transactions.",
  "errors.category_not_found": "Catégorie inconnue.",
  "errors.category_kind_mismatch": "Cette catégorie ne correspond pas au type choisi.",
  "errors.default": "Une erreur est survenue. Veuillez réessayer.",
} as const;

export type FrKey = keyof typeof fr;

export function t(key: FrKey): string {
  return fr[key];
}
