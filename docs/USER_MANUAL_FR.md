# FinSight — Manuel utilisateur (FR)

FinSight est votre compagnon de finances personnelles et professionnelles : transactions, budgets, imports bancaires, reçus, comptabilité en partie double — tout en dinars tunisiens (TND, 3 décimales).

## Premiers pas

1. **Créer un compte** : « Créer un compte » — mot de passe de 12 caractères minimum, éviter les mots de passe courants.
2. **Renseigner le profil** : Réglages → nom complet, changement de mot de passe.
3. **Vos catégories** sont créées automatiquement (Alimentation, Logement, Transport…) ; complétez-les selon vos habitudes.

## Suivre ses transactions

- **Ajouter** : bouton « + » → montant (virgule française acceptée : `12,5` devient `12.500`), type, catégorie, note, date (JJ/MM/AAAA), compte.
- **Catégorie suggérée (nouveau)** : dès que vous tapez une note (ex. « courses carrefour »), FinSight propose les catégories les plus probables d'après **vos propres habitudes** — touchez la suggestion pour l'appliquer. Plus vous utilisez l'app, plus les suggestions sont pertinentes (au moins 5 transactions notées sont nécessaires).
- **Modifier/supprimer** : touchez une transaction dans la liste.

## Budgets et alertes

- Réglages → onglet Budgets : fixez un plafond mensuel global ou par catégorie, avec un seuil d'alerte (80 % par défaut).
- **Notifications (nouveau)** : quand vos dépenses du mois franchissent le seuil puis la limite d'un budget, une notification apparaît dans le centre (cloche « Notifications & alertes »). Une seule notification par budget, mois et niveau — pas de spam.
- Le centre vous permet de tout marquer lu et de **désactiver les alertes** (préférences).

## Importer son historique

- **CSV / Excel** : Réglages → « Imports CSV / Excel ». Colonnes reconnues (FR/EN) : date, type, montant, catégorie, note. Si une ligne est invalide, **rien** n'est importé et les erreurs s'affichent ligne par ligne ; tout import réussi peut être **annulé** (rollback).
- **Banque (sandbox)** : « Banque (sandbox) » — liez un compte de démonstration et synchronisez les mouvements du trimestre ; les doublons sont ignorés automatiquement.

## Reçus et rapports

- **Reçus (OCR)** : photographiez un reçu ; FinSight extrait montant et date (traitement 100 % local), propose le rapprochement avec une transaction existante et archive le fichier.
- **Rapports** : rapport mensuel de dépenses à l'écran, exportable en PDF.
- **Comptabilité (professionnel)** : journal en partie double, bilan, compte de résultat, récapitulatif TVA (7/13/19 %), actifs et amortissements — exports Excel pour votre comptable.

## Agences & distributeurs (nouveau)

Réglages → « Agences & distributeurs » : autorisez la localisation, FinSight affiche les agences et distributeurs de la banque de démonstration les plus proches (distance, filtre, ouverture dans Plans). Le bouton « Vue carte » dessine les mêmes résultats sur une carte : fond OpenStreetMap, déplacement au doigt, zoom +/-, épingles colorées par type — touchez une épingle pour retrouver la fiche (adresse, distance, ouverture dans Plans). *Catalogue de démonstration : positions approximatives en centre-ville.*

## Hors ligne (nouveau)

Plus de réseau ? Continuez à créer, modifier et supprimer des transactions : les changements sont mis en file d'attente sur l'appareil et **synchronisés automatiquement** au retour de la connexion (premier plan). Les rejeux ne créent jamais de doublons. La **lecture** aussi résiste au hors-ligne : le tableau de bord, la liste des transactions (première page), les comptes, les budgets et les agences sont conservés dans un cache local SQLite et resservis avec un bandeau ambre « Hors ligne — données locales du … » quand le serveur est injoignable. Ce cache est effacé à chaque déconnexion : rien ne fuite vers le prochain utilisateur d'un appareil partagé.

## Comptes, entités et données

- **Entités** : séparez finances personnelles et professionnelles ; chaque compte appartient à une entité.
- **Comptes** : espèces, bancaire, carte, épargne — avec solde d'ouverture ; l'archivage gèle un compte fermé.
- **Sécurité** : vos jetons sont stockés chiffrés sur l'appareil ; « Fermer toutes les sessions » déconnecte partout.

## Administrateurs

Les comptes avec rôle « admin » voient une entrée « Console d'administration » dans les Réglages : statistiques de la plateforme, gestion des utilisateurs (rôles, activation/désactivation) et journal d'audit. Un administrateur ne peut pas modifier son propre compte — protection anti-verrouillage.

## Questions fréquentes

- **Montants** : trois décimales (le millime), saisie `12,5` ou `12.5` acceptée.
- **Mot de passe oublié** : contactez l'administrateur de votre déploiement (la réinitialisation par e-mail n'est pas incluse).
- **Les suggestions ML se trompent ?** Elles apprennent de vous : catégorisez correctement quelques transactions et réessayez.
