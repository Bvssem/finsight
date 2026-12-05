# FinSight — Stratégie de test

## Backend (pytest)

```bash
make test-mongo    # démarre un MongoDB jetable (téléchargement unique mis en cache)
make test-backend  # pytest --cov=app --cov-report=term
```

- **Couverture actuelle : 96 %** (5 232 instructions, 453 tests) ; services 91–100 %. Seuil projet : ≥ 80 %.
- Chaque test repart d'une base **vidée** (fixture `app` : drop avant/après) — aucune fuite entre tests.
- MongoDB réel (mongodb-memory-server démarre un vrai `mongod`) : les validateurs JSON Schema, les index uniques et GridFS sont testés pour de vrai, pas simulés.

### Familles de tests

| Fichier | Périmètre |
| --- | --- |
| `test_auth_*`, `test_refresh_rotation` | Inscription, connexion, verrouillage, rotation/rejeu des refresh tokens |
| `test_transactions`, `test_categories`, `test_accounts`, `test_entities`, `test_users` | CRUD + IDOR (2e utilisateur systématique) |
| `test_budgets`, `test_stats` | Progression exacte TND, agrégations |
| `test_imports`, `test_bank` | Tout-ou-rien, rollback, sync sandbox déterministe |
| `test_documents`, `test_receipts`, `test_reports` | Magic bytes, OCR, exports |
| `test_accounting`, `test_assets` | Partie double, TVA, amortissements |
| `test_ml`, `test_notifications`, `test_branches`, `test_sync`, `test_admin`, `test_security_headers` | **Sprint 8** (voir ci-dessous) |

### Points notables Sprint 8

- **ML** : le classifieur est testé unitairement (tokenisation, softmax = 1, classes à échantillon unique ignorées, lissage) **et** via l'API (modèle par utilisateur, filtre par type, réponses « pas assez d'historique »).
- **Notifications** : cycle complet par l'API publique — franchissement warning puis exceeded, **déduplication**, respect des préférences, résilience (l'échec d'évaluation n'échoue jamais la mutation ; testé par monkeypatch).
- **Sync** : idempotence create (rejeu ⇒ `duplicate`), `noop` sur suppression déjà effective, erreurs par item sans bloquer le lot, isolation entre utilisateurs, curseur incrémental.
- **Admin** : premier admin promu **directement en base** (comme un opérateur), perte d'accès immédiate après rétrogradation, révocation des sessions à la désactivation, journal d'audit filtrable.
- **Piège d'index documenté** : l'index unique `(user_id, client_uuid)` doit être **partiel** (`partialFilterExpression`), pas sparse — la suite le protège par régression (deux transactions normales successives).

## Mobile (Jest + React Native Testing Library)

```bash
cd mobile && npm test        # 124 tests
npm run typecheck            # tsc --noEmit
npm run lint                 # eslint (0 erreur)
```

- Écrans rendus avec providers (QueryClient, thème) et API **mockée** — tests de comportement UI, pas d'implémentation.
- `outbox.test.ts` (Sprint 8) : file d'attente hors ligne — ordre FIFO, réconciliation des réponses push, tentatives max avant abandon, persistance au redémarrage, vidange no-op sur file vide.
- `branches.test.ts` : URI `geo:` pour l'ouverture dans Plans.

## Qualité statique (local, sans CI)

| Outil | Portée | État |
| --- | --- | --- |
| black | `backend/app` + `tests` (134 fichiers) | ✅ |
| ruff | idem (E/W/F/I/B/UP/C4/SIM/RUF) | ✅ |
| mypy | `backend/app` (105 fichiers) | ✅ |
| eslint + tsc | `mobile/src` | ✅ |
| prettier | fichiers Sprint 8 formatés (base historique non contrainte) | ✅ |

## Comment ajouter un test

1. Backend : un test par comportement observable (statut HTTP + enveloppe d'erreur), jamais les internals d'un service.
2. Toujours prévoir le **deuxième utilisateur** (`second_user_headers`) dès qu'une ressource est créée — c'est le test anti-IDOR.
3. Mobile : mocker le module `../api/*` du composant testé, rendre avec `ThemeProvider` + `QueryClientProvider`.
