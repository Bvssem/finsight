# FinSight — Manuel utilisateur (FR)

FinSight est votre compagnon de finances personnelles et professionnelles : transactions, budgets, imports bancaires, reçus, comptabilité en partie double — tout en dinars tunisiens (TND, 3 décimales).

## Premiers pas

1. **Créer un compte** : « Créer un compte » — mot de passe de 12 caractères minimum, éviter les mots de passe courants.
2. **Renseigner le profil** : Réglages → nom complet, changement de mot de passe.
3. **Vos catégories** sont créées automatiquement (Alimentation, Logement, Transport…) ; complétez-les selon vos habitudes.

## Suivre ses transactions

- **Ajouter** : bouton « + » → montant (virgule française acceptée : `12,5` devient `12.500`), type, catégorie, note, date (JJ/MM/AAAA), compte.
- **Rechercher (nouveau)** : la barre « Rechercher dans les notes… » filtre la liste sur le texte des notes — insensible à la casse et aux accents (« CAFE » trouve « Café »). Touchez « Rechercher » pour appliquer, « Effacer la recherche » pour tout réafficher. La recherche se combine avec les filtres Dépenses/Revenus et la pagination « Charger plus ».
- **Catégorie suggérée (nouveau)** : dès que vous tapez une note (ex. « courses carrefour »), FinSight propose les catégories les plus probables d'après **vos propres habitudes** — touchez la suggestion pour l'appliquer. Plus vous utilisez l'app, plus les suggestions sont pertinentes (au moins 5 transactions notées sont nécessaires).
- **Portée personnel / professionnel (nouveau)** : chaque transaction peut être marquée « Personnel » ou « Professionnel » (section **Portée** du formulaire — « Non définie » par défaut). Dès que vous tapez une note, une **portée suggérée** apparaît (ex. « Professionnel · 64 % ») : touchez-la pour l'appliquer, ou choisissez vous-même une puce pour corriger — chaque correction améliore les prochaines suggestions. La liste des transactions affiche un badge « Pro » / « Perso » sur les transactions portées. Après **au moins 10 transactions étiquetées** (5 par portée), le modèle est entraîné sur vos seules habitudes ; avant ça, un jeu de démarrage français intégré répond à sa place. Vos données ne servent jamais un autre utilisateur.

- **Localisation (nouveau)** : dans le formulaire, la section « Localisation (optionnelle) » propose « Utiliser ma position » — la permission vous est demandée au moment du clic (jamais à l'ouverture de l'écran). La position capturée s'affiche (ex. `36.8065, 10.1815`) et peut être **retirée** d'une touche ; en modification d'une dépense déjà localisée, la position est proposée telle quelle.
- **Carte des dépenses (nouveau)** : le bouton « Carte des dépenses » de l'écran Transactions dessine vos dépenses localisées sur une carte OpenStreetMap (Leaflet). Filtrez par **période** (Ce mois-ci / 3 mois / 12 mois / Tout) et par **catégorie** ; touchez un repère coloré pour afficher ses détails (note, montant, date, coordonnées). La carte charge toutes les pages du filtre ; seules les dépenses **avec** position apparaissent.
- **Modifier/supprimer** : touchez une transaction dans la liste.

## Budgets et alertes

- Réglages → onglet Budgets : fixez un plafond mensuel global ou par catégorie, avec un seuil d'alerte (80 % par défaut).
- **Notifications (nouveau)** : quand vos dépenses du mois franchissent le seuil puis la limite d'un budget, une notification apparaît dans le centre (cloche « Notifications & alertes »). Une seule notification par budget, mois et niveau — pas de spam.
- **Dépense atypique (nouveau)** : si une dépense que vous venez d'enregistrer est signalée par le détecteur d'anomalies (montant très au-dessus de votre habitude pour la même catégorie), une notification « Dépense atypique » vous prévient immédiatement — une seule fois par dépense. Elle indique le montant, votre médiane habituelle et la gravité.
- Le centre vous permet de tout marquer lu et de **désactiver chaque famille d'alertes** indépendamment (budget, rapport hebdomadaire, dépense atypique).

## Importer son historique

- **CSV / Excel** : Réglages → « Imports CSV / Excel ». Colonnes reconnues (FR/EN) : date, type, montant, catégorie, note, portée (`scope`/`portée` : `personnel`/`perso` ou `professionnel`/`pro`, vide = sans portée). Si une ligne est invalide, **rien** n'est importé et les erreurs s'affichent ligne par ligne ; tout import réussi peut être **annulé** (rollback).

- **CSV / Excel** : Réglages → « Imports CSV / Excel ». Colonnes reconnues (FR/EN) : date, type, montant, catégorie, note, et depuis la Tâche 10 les colonnes optionnelles `latitude`/`lat` et `longitude`/`lng`/`long` (virgule décimale acceptée, les deux colonnes doivent être présentes ensemble). Si une ligne est invalide, **rien** n'est importé et les erreurs s'affichent ligne par ligne ; tout import réussi peut être **annulé** (rollback).
- **Banque (sandbox)** : « Banque (sandbox) » — liez un compte de démonstration et synchronisez les mouvements du trimestre ; les doublons sont ignorés automatiquement.

## Reçus et rapports

- **Reçus (OCR)** : photographiez un reçu ; FinSight extrait montant et date (traitement 100 % local), propose le rapprochement avec une transaction existante et archive le fichier.
- **Étiquettes et rétention (nouveau)** : sur chaque reçu, saisissez une **étiquette** (ex. `impots-2026`, max. 20 par reçu) et touchez « Ajouter l'étiquette » ; touchez une étiquette (`#impots-2026 ✕`) pour la retirer. Le commutateur **Rétention** marque un justificatif à conserver (fin d'exercice, contrôle fiscal) — les reçus marqués se retrouvent avec le filtre « Rétention ».
- **Recherche et filtres (nouveau)** : la barre « Rechercher un fichier ou une étiquette… » cherche dans les noms de fichiers **et** les étiquettes (casse et accents ignorés) ; les pastilles `#étiquette` sous la barre affinent la liste (un reçu doit porter toutes les étiquettes choisies). La liste est paginée — « Charger plus » affiche la page suivante.
- **Rapports** : rapport mensuel de dépenses à l'écran, exportable en PDF.
- **Comptabilité (professionnel)** : journal en partie double, bilan, compte de résultat, balance générale, récapitulatif TVA, actifs et amortissements — exports Excel **et PDF** pour votre comptable.

## Notes de frais (nouveau)

Regroupez vos dépenses professionnelles en notes de frais à faire valider — Réglages → « Notes de frais ».

- **Créer une note** : « Nouvelle note de frais » → un titre, une période optionnelle (bouton « Ajouter une période » puis navigation au mois ‹ ›, ou « Aucune période »), puis cochez vos dépenses dans le sélecteur. Seules vos **dépenses** peuvent figurer dans une note (jamais un revenu), et une dépense ne peut appartenir qu'à **une seule note non rejetée** — le total est calculé par le serveur et affiché en direct en bas de l'écran. La note démarre en **brouillon**.
- **Soumettre** : dans le détail d'un brouillon, « Soumettre pour validation » envoie la note à la décision (elle devient **Soumise** et ne peut plus être modifiée). Le total est recalculé au moment de la soumission — si le montant d'une dépense a changé depuis la création du brouillon, c'est le montant à jour qui est soumis.
- **Décision (administrateur)** : une note soumise est approuvée ou rejetée par un administrateur — jamais par son propre auteur. En cas de rejet, le motif s'affiche dans le détail ; « Modifier » **rouvre la note en brouillon** pour la corriger et la resoumettre.
- **Brouillons uniquement** : seuls les brouillons se modifient ou se suppriment (suppression en deux touches). Une note rejetée se rouvre d'abord par « Modifier ».
- **Dépenses verrouillées** : une dépense incluse dans une note non rejetée ne peut plus être supprimée (ni emportée par une annulation d'import) — retirez-la de la note d'abord. Une dépense supprimée après un rejet apparaît comme « Transaction supprimée » dans le détail.
- **PDF** : « Télécharger le PDF » dans le détail enregistre la note de frais imprimable (titre, période, statut, lignes avec catégories, total, décision) dans le cache de l'application.
- **Filtres** : la liste filtre par statut (Brouillons, Soumises, Approuvées, Rejetées) et se charge par pages de vingt (« Charger plus »).

## Assistant financier (nouveau)

Accueil → « Assistant » : posez une question structurée sur **vos propres** dépenses et obtenez une réponse en français, calculée à partir de vos données — sans IA générative externe.

- **Cinq suggestions** : « Total par catégorie », « Plus grosse dépense », « État des budgets », « Évolution vs mois dernier », « Principaux commerçants » — touchez une puce pour poser la question.
- **Choisir le mois** : le sélecteur ‹ › au-dessus des puces fixe le mois des trois questions datées (total, plus grosse dépense, commerçants). « État des budgets » et « Évolution vs mois dernier » portent toujours sur le mois courant.
- **Les chiffres utilisés** : sous chaque réponse, le bloc « Chiffres utilisés » détaille les montants exacts qui ont servi à construire la phrase (totaux, catégories, budgets, écart en %…).
- **Commerçants** : les « commerçants » sont reconnus à partir des **notes** de vos dépenses (regroupées sans tenir compte de la casse) — notez vos achats (« Monoprix », « Uber »…) pour des réponses pertinentes.

## Agences & distributeurs (nouveau)

Réglages → « Agences & distributeurs » : autorisez la localisation, FinSight affiche les agences et distributeurs de la banque de démonstration les plus proches (distance, filtre, ouverture dans Plans). Le bouton « Vue carte » dessine les mêmes résultats sur une carte : fond OpenStreetMap, déplacement au doigt, zoom +/-, épingles colorées par type — touchez une épingle pour retrouver la fiche (adresse, distance, ouverture dans Plans). *Catalogue de démonstration : positions approximatives en centre-ville.*

## Comptabilité : extournes, balance, TVA (nouveau)

- **Écritures & extournes** : le journal reste immuable ; pour corriger une erreur, touchez « Extourner » sur une écriture de l'écran Journal — FinSight crée l'écriture miroir (débit ↔ crédit, TVA conservée) et marque la paire (« Extournée » sur l'original, « Extourne » sur le miroir). Une écriture ne peut être extournée qu'une fois, et une extourne ne s'extourne pas. L'extourne est datée du jour de la correction ; la date, la référence et la note peuvent être précisées via l'API.
- **Historique paginé** : l'écran Journal charge les écritures vingt par vingt — « Charger plus » en affiche la page suivante. Hors ligne, la première page est servie depuis le cache local (bandeau « données locales ») ; les pages suivantes nécessitent le réseau.
- **Trésorerie et prévision** : l'écran Comptabilité affiche, pour vos comptes de caisse et de banque, le flux net de chacun des 6 mois complets précédents, les soldes d'ouverture et de clôture, et une **prévision pour le mois en cours = moyenne arithmétique de ces 6 flux nets** (méthode simple, sans saisonnalité). Export Excel et PDF.
- **Balance générale** : l'écran Comptabilité affiche la balance à fin de mois — total débits, total crédits et la vérification « Équilibrée : total débits = total crédits ». Export Excel inclus.
- **TVA signée** : une extourne de vente déduit la TVA collectée **du trimestre de l'extourne** (comme un avoir réel) ; la déclaration trimestrielle peut donc montrer un trimestre négatif.
- **Taux de TVA configurables** : par défaut 7 / 13 / 19 %. Dans l'écran Comptabilité, section « Taux de TVA » : touchez un taux pour le retirer, saisissez un nombre et « Ajouter » pour l'ajouter, puis « Enregistrer les taux » (1 à 8 taux entiers entre 1 et 100, sans doublon). Les **nouvelles** écritures sont validées contre vos taux — le formulaire du journal n'affiche que vos taux ; la déclaration continue d'afficher les taux historiques des écritures déjà saisies.
- **Exports PDF** : bilan, compte de résultat et récapitulatif TVA s'exportent aussi en PDF prêt à imprimer (boutons « Exporter … (PDF) »), en plus des exports Excel.

## Hors ligne (nouveau)

Plus de réseau ? Continuez à créer, modifier et supprimer des transactions : les changements sont mis en file d'attente sur l'appareil et **synchronisés automatiquement** au retour de la connexion (premier plan). Les rejeux ne créent jamais de doublons. La **lecture** aussi résiste au hors-ligne : le tableau de bord, la liste des transactions (première page), les comptes, les budgets et les agences sont conservés dans un cache local SQLite et resservis avec un bandeau ambre « Hors ligne — données locales du … » quand le serveur est injoignable. Ce cache est effacé à chaque déconnexion : rien ne fuit vers le prochain utilisateur d'un appareil partagé.

## Comptes, entités et données

- **Entités** : séparez finances personnelles et professionnelles ; chaque compte appartient à une entité.
- **Comptes** : espèces, bancaire, carte, épargne — avec solde d'ouverture ; l'archivage gèle un compte fermé.
- **Sécurité** : vos jetons sont stockés chiffrés sur l'appareil ; « Fermer toutes les sessions » déconnecte partout.

## Administrateurs

Les comptes avec rôle « admin » voient une entrée « Console d'administration » dans les Réglages : statistiques de la plateforme, gestion des utilisateurs (rôles, activation/désactivation) et journal d'audit. Un administrateur ne peut pas modifier son propre compte — protection anti-verrouillage.

## Questions fréquentes

- **Montants** : trois décimales (le millime), saisie `12,5` ou `12.5` acceptée.
- **La carte reste vide ?** Les fonds de carte (tuiles OpenStreetMap et bibliothèque Leaflet) sont chargés depuis des CDN publics **sans clé API** : sans réseau, la zone de carte reste grise mais les repères conservent leur position. Les coordonnées saisies ne sont jamais envoyées ailleurs qu'à votre propre serveur FinSight ; le journal d'audit interne n'enregistre pas les valeurs de position.
- **Mot de passe oublié** : contactez l'administrateur de votre déploiement (la réinitialisation par e-mail n'est pas incluse).
- **Les suggestions ML se trompent ?** Elles apprennent de vous : catégorisez correctement quelques transactions et réessayez. C'est pareil pour la portée : marquez quelques transactions « Personnel »/« Professionnel », les suggestions suivent (10 transactions étiquetées suffisent pour un modèle entièrement vôtre) ; les métadonnées de vos modèles (versions et métriques) font partie de l'export de vos données.
