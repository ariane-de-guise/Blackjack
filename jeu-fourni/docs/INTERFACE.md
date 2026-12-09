# Lire une observation et reprendre une commande

Le client local applique `esc-api-v1` et les règles `esc-blackjack-a26-v1`. Le moteur est la source des règles; les choix d’action appartiennent au joueur. Les identifiants sont opaques.

## 1. Appeler les cinq opérations

| Méthode | Résultat |
| --- | --- |
| `create_session(config_ref, model_ref, request_id)` | Réserve 1 000, main `ready`, révision 0. |
| `observe(session_id)` | Observation courante. |
| `start_hand(session_id, expected_revision, request_id, *, stake=None)` | Distribution avec mise optionnelle, parfois règlement immédiat. |
| `act(session_id, action, expected_revision, request_id)` | `hit` ou `hold` en décision active. |
| `close_session(session_id, expected_revision, request_id)` | Interruption confirmée, ou état final déjà obtenu. |

Le client ajoute `protocol_version` aux commandes JSON. Les noms `config_ref` et `model_ref` sont des références déclaratives de 1 à 128 caractères; ils ne modifient pas les règles ou les bornes du moteur. Un `request_id` contient de 1 à 128 lettres ASCII, chiffres, tirets ou soulignements. Il est unique parmi toutes les mutations de l'identité, y compris la création. Chaque révision attendue est un entier positif ou nul; les booléens et chaînes numériques sont refusés.

Pour miser 75 GP avant la distribution, utiliser le même appel avec le client local ou HTTPS.

```python
observation = client.start_hand(session_id, revision, request_id, stake=75)
```

`stake` accepte un entier de 25 à 100 GP inclusivement, dans la limite de la réserve disponible. La mise est fixée avant la distribution et s’applique à cette seule main. Une mise invalide donne `invalid_payload` sans débit ni distribution.

Sans `stake`, la mise demandée est de 50 GP. Après une première mise explicite, la séance se poursuit tant que la réserve permet de miser au moins 25 GP. Avec une réserve de 25 à 49 GP, il faut donc indiquer le montant à miser.

Pour un appel HTTP direct, ajouter `stake` uniquement au JSON de `POST /api/v1/sessions/{session_id}/hands`.

Les champs inconnus, les autres actions, les graines et les données de paquet sont refusés.

## 2. Lire les champs publics

| Champs | Lecture |
| --- | --- |
| `protocol_version`, `ruleset_id` | Versions du contrat et des règles. |
| `session_id`, `hand_id`, `revision` | Séance, main et révision courantes; la main est nulle avant distribution. |
| `session_status`, `end_reason`, `hand_status` | Séance active/finale, raison éventuelle, main `ready`, `decision` ou `hand_over`. |
| `bankroll`, `bankroll_before_hand`, `bet_pending` | Réserve disponible, réserve avant main et mise encore en attente. |
| `player_cards`, `player_total`, `player_usable_ace` | Cartes du joueur, total et présence d'un as utilisable à 11. |
| `dealer_upcard`, `dealer_cards`, `dealer_total` | Avant règlement : une seule carte visible, total nul. Après règlement normal : cartes complètes et total. |
| `legal_actions` | `['hit','hold']` en décision active, liste vide autrement. |
| `shoe_id`, `shoe_reset`, `visible_events` | Génération du paquet et cartes devenues visibles dans la dernière transition. |
| `result` | Nul avant règlement; sinon résultat détaillé de la main. |
| `limits` | Bornes de mains, temps, inactivité et rétention, échéance effective et compteur de mains réglées. |

Les cartes sont des objets `{rank, suit}`. Rangs : `2` à `10`, `J`, `Q`, `K`, `A`; couleurs : `clubs`, `diamonds`, `hearts`, `spades`. Les cartes invisibles n'ont aucun objet de remplacement contenant leur valeur.

Chaque événement contient exactement `event_id`, `shoe_id`, `hand_id`, `owner` et `card`. Les identifiants d'événement sont des chaînes uniques dans la séance; ils n'ont pas de trou causé par une carte cachée. À la distribution : joueur, croupier visible, joueur. À la résolution : carte cachée puis tirages éventuels du croupier. Un tirage joueur précède ces révélations. `GET` restitue les événements de la dernière transition; les relire ne signifie pas qu'ils se sont produits de nouveau.

Un résultat contient `outcome` (`win`, `tie`, `loss`), `reason`, `stake`, `credit`, `net_gain`, `bankroll_before`, `bankroll_after`. Les raisons sont `player_natural`, `dealer_natural`, `both_natural`, `player_bust`, `dealer_bust`, `higher_total`, `lower_total`, `equal_total`.

`limits` contient `max_hands`, `max_seconds`, `idle_seconds`, `retention_seconds`, `expires_at` (secondes Unix) et `hands_settled`. L'inactivité est mesurée depuis la dernière mutation acceptée; une lecture ou une répétition ne prolonge pas une séance. Une lecture peut constater et enregistrer l'expiration effective. Les heures et durées ne sont pas des entrées du modèle initial.

## 3. Reprendre sans doubler la mise

Une commande acceptée augmente la révision une fois. Une répétition avec le même identifiant et le même contenu renvoie la réponse initiale, même si la révision a changé depuis. Un contenu différent sous le même identifiant provoque un conflit. Deux commandes différentes visant la même révision ne peuvent pas toutes deux être appliquées.

Conserver la commande, sa révision et son `request_id` lorsqu’une réponse doit être reprise. Relire avec `observe` ou reprendre à l’identique, sans transformer la relecture en nouvelle visite ou en nouveau résultat. La réponse d’une mutation indique la transition réellement obtenue; une échéance peut avoir finalisé la séance avant l’action.

La période de reprise finit `retention_seconds` après la fin effective de la séance. À l'accès suivant cette période, les états/cartes et réponses conservées sont purgés; une trace minimale identité–identifiant empêche de recréer une ancienne séance et provoque 410. Une interruption ou expiration conserve les seules mains réellement réglées.

Le client local conserve l’état en mémoire pendant son exécution. Sauvegarder les traces avant de quitter le processus; un nouveau client ne restaure pas l’état de l’ancien.

## 4. Interpréter les erreurs locales

Une erreur métier lève `GameError`; `error.as_dict()` donne son code et son message.

| Code métier | Réaction |
| --- | --- |
| `invalid_payload`, `unsupported_version` | Corriger les champs, types, valeurs ou la version. |
| `session_not_found` | Vérifier l’identifiant de séance. |
| `revision_conflict`, `invalid_transition`, `idempotency_conflict` | Relire et vérifier la commande; garder l’identifiant et le contenu d’une reprise. |
| `session_gone` | Rétention terminée; conserver l’incident, sans recréer silencieusement le même essai. |

Une échéance peut finaliser la séance avant une action. Sa réponse porte alors la raison réelle, sans défaite inventée. Les champs privés du moteur, fixtures et accès de débogage ne sont jamais des observations autorisées du joueur.
