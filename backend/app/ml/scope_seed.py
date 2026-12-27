"""Cold-start dataset for the scope classifier (task 9).

A user who just enabled the scope feature has few (or zero) labelled
transactions — not enough to train a personalised TF-IDF + LogisticRegression
model (the minimum is
``SCOPE_MIN_TRAINING_SAMPLES`` = 10 labelled transactions, at least
``SCOPE_MIN_SAMPLES_PER_CLASS`` = 5 per scope). Until then, suggestions are
served by a **cold-start model** trained on this shipped seed dataset — plain
French notes typical of Tunisian personal vs. professional spending — plus,
when available, the user's own few labelled rows.

The vocabulary of each class is kept deliberately consistent (a handful of
recurring merchant/activity words) so the TF-IDF features separate the two
scopes from the very first suggestion. This is synthetic data shipped with
the source code: it is NOT another user's data, and no user data ever enters
another user's model.
"""

from __future__ import annotations

#: (note, scope) seed examples — French, balanced between the two classes.
COLD_START_SAMPLES: tuple[tuple[str, str], ...] = (
    # ----- personal (22) -----
    ("Courses Monoprix", "personal"),
    ("Courses Carrefour Market", "personal"),
    ("Courses supermarché Aziza", "personal"),
    ("Courses supermarché Géant", "personal"),
    ("Courses marché fruits et légumes", "personal"),
    ("Boulangerie pain du matin", "personal"),
    ("Boucherie viande semaine", "personal"),
    ("Pharmacie du centre", "personal"),
    ("Pharmacie médicaments", "personal"),
    ("Cinéma Le Colisée", "personal"),
    ("Restaurant en famille", "personal"),
    ("Café entre amis", "personal"),
    ("Pizzeria livraison", "personal"),
    ("Snack shawarma", "personal"),
    ("Loyer appartement", "personal"),
    ("Abonnement salle de sport", "personal"),
    ("Coiffeur coupe", "personal"),
    ("Achat vêtements Zara", "personal"),
    ("Cadeau anniversaire", "personal"),
    ("Électricité STEG maison", "personal"),
    ("Eau SONEDE maison", "personal"),
    ("Recharge téléphone personnel", "personal"),
    # ----- professional (22) -----
    ("Facture client ABC Sarl", "professional"),
    ("Facture client Société Gamma", "professional"),
    ("Facture mission consulting", "professional"),
    ("Fournisseur informatique écrans", "professional"),
    ("Fournisseur bureautique ramette papier", "professional"),
    ("Achat fournitures bureau", "professional"),
    ("Réunion client déjeuner", "professional"),
    ("Réunion équipe projet", "professional"),
    ("Formation équipe vente", "professional"),
    ("Mission consulting Sfax", "professional"),
    ("Déplacement client Gabès", "professional"),
    ("Hôtel frais de mission", "professional"),
    ("Honoraires comptable", "professional"),
    ("Honoraires avocat conseil société", "professional"),
    ("Loyer bureau", "professional"),
    ("Assurance professionnelle", "professional"),
    ("Abonnement Orange Pro", "professional"),
    ("Abonnement logiciel comptable", "professional"),
    ("Impression cartes de visite", "professional"),
    ("Location salle conférence", "professional"),
    ("Campagne pub page pro", "professional"),
    ("Frais bancaires compte pro", "professional"),
)
