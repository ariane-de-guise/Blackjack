"""Connexion concours : mêmes cinq appels que le moteur local fourni."""
from dataclasses import dataclass

__all__ = ['LocalClient', 'Limits', 'GameError', 'TransportUncertain']
OFFICIAL_URL = 'https://blackjack.eleduc.ca'


@dataclass(frozen=True)
class Limits:
    """Import conservé pour compatibilité; le serveur fixe ses propres limites."""
    max_hands: int
    max_seconds: float
    idle_seconds: float
    retention_seconds: float

    def __post_init__(self):
        if type(self.max_hands) is not int or self.max_hands <= 0:
            raise ValueError('max_hands doit être un entier positif.')
        for value in (self.max_seconds, self.idle_seconds, self.retention_seconds):
            if type(value) not in (int,float) or not isfinite(value) or value <= 0:
                raise ValueError('Les durées doivent être positives et finies.')


def _journal_prive_par_defaut():
    if os.name == 'nt':
        local = os.environ.get('LOCALAPPDATA')
        if not local:
            raise ValueError('Dossier privé LOCALAPPDATA indisponible; contacter le professeur.')
        directory = Path(local) / 'BlackjackConcours'
    else:
        directory = Path.home() / '.local/state/blackjack-concours'
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != 'nt':
        directory.chmod(0o700)
    return directory / 'reprise.json'


# --- Transport fourni : ne nécessite aucune modification étudiante. ---


# Source qualifiée : concours_contract.py

"""Validation du sous-ensemble JSON Schema employé par le contrat figé fourni.

Ce module n'est pas un validateur JSON Schema général. Toute évolution du schéma
doit être revue avec lui. Aucune dépendance du serveur ou du moteur n'est requise.
"""
import json
from math import isfinite
from pathlib import Path
import re

PROTOCOL = 'concours-api-v1'
RULESET = 'concours-blackjack-a26-v1'
CONTRACT = PROTOCOL + '/' + RULESET
SCHEMA = json.loads('{\n  "$defs": {\n    "Card": {\n      "additionalProperties": false,\n      "properties": {\n        "rank": {\n          "enum": [\n            "2",\n            "3",\n            "4",\n            "5",\n            "6",\n            "7",\n            "8",\n            "9",\n            "10",\n            "J",\n            "Q",\n            "K",\n            "A"\n          ],\n          "title": "Rank",\n          "type": "string"\n        },\n        "suit": {\n          "enum": [\n            "clubs",\n            "diamonds",\n            "hearts",\n            "spades"\n          ],\n          "title": "Suit",\n          "type": "string"\n        }\n      },\n      "required": [\n        "rank",\n        "suit"\n      ],\n      "title": "Card",\n      "type": "object"\n    },\n    "Event": {\n      "additionalProperties": false,\n      "properties": {\n        "event_id": {\n          "title": "Event Id",\n          "type": "string"\n        },\n        "shoe_id": {\n          "title": "Shoe Id",\n          "type": "string"\n        },\n        "hand_id": {\n          "title": "Hand Id",\n          "type": "string"\n        },\n        "owner": {\n          "enum": [\n            "player",\n            "dealer"\n          ],\n          "title": "Owner",\n          "type": "string"\n        },\n        "card": {\n          "$ref": "#/$defs/Card"\n        }\n      },\n      "required": [\n        "event_id",\n        "shoe_id",\n        "hand_id",\n        "owner",\n        "card"\n      ],\n      "title": "Event",\n      "type": "object"\n    },\n    "PublicLimits": {\n      "additionalProperties": false,\n      "properties": {\n        "max_hands": {\n          "type": "integer",\n          "const": 1000\n        },\n        "max_seconds": {\n          "title": "Max Seconds",\n          "type": "number",\n          "exclusiveMinimum": 0\n        },\n        "idle_seconds": {\n          "title": "Idle Seconds",\n          "type": "number",\n          "exclusiveMinimum": 0\n        },\n        "retention_seconds": {\n          "title": "Retention Seconds",\n          "type": "number",\n          "exclusiveMinimum": 0\n        },\n        "expires_at": {\n          "title": "Expires At",\n          "type": "number"\n        },\n        "hands_settled": {\n          "title": "Hands Settled",\n          "type": "integer",\n          "minimum": 0,\n          "maximum": 1000\n        }\n      },\n      "required": [\n        "max_hands",\n        "max_seconds",\n        "idle_seconds",\n        "retention_seconds",\n        "expires_at",\n        "hands_settled"\n      ],\n      "title": "PublicLimits",\n      "type": "object"\n    },\n    "Result": {\n      "additionalProperties": false,\n      "properties": {\n        "outcome": {\n          "enum": [\n            "win",\n            "tie",\n            "loss"\n          ],\n          "title": "Outcome",\n          "type": "string"\n        },\n        "reason": {\n          "enum": [\n            "player_natural",\n            "dealer_natural",\n            "both_natural",\n            "player_bust",\n            "dealer_bust",\n            "higher_total",\n            "lower_total",\n            "equal_total"\n          ],\n          "title": "Reason",\n          "type": "string"\n        },\n        "stake": {\n          "title": "Stake",\n          "type": "integer"\n        },\n        "credit": {\n          "title": "Credit",\n          "type": "integer"\n        },\n        "net_gain": {\n          "title": "Net Gain",\n          "type": "integer"\n        },\n        "bankroll_before": {\n          "title": "Bankroll Before",\n          "type": "integer"\n        },\n        "bankroll_after": {\n          "title": "Bankroll After",\n          "type": "integer"\n        }\n      },\n      "required": [\n        "outcome",\n        "reason",\n        "stake",\n        "credit",\n        "net_gain",\n        "bankroll_before",\n        "bankroll_after"\n      ],\n      "title": "Result",\n      "type": "object"\n    },\n    "CreateCommand": {\n      "type": "object",\n      "additionalProperties": false,\n      "required": [\n        "protocol_version",\n        "request_id",\n        "config_ref",\n        "model_ref"\n      ],\n      "properties": {\n        "protocol_version": {\n          "const": "concours-api-v1",\n          "type": "string"\n        },\n        "request_id": {\n          "type": "string",\n          "pattern": "^[A-Za-z0-9_-]{1,128}$",\n          "minLength": 1,\n          "maxLength": 128,\n          "not": {\n            "pattern": "[^A-Za-z0-9_-]"\n          }\n        },\n        "config_ref": {\n          "type": "string",\n          "minLength": 1,\n          "maxLength": 128\n        },\n        "model_ref": {\n          "type": "string",\n          "minLength": 1,\n          "maxLength": 128\n        }\n      }\n    },\n    "StartCommand": {\n      "type": "object",\n      "additionalProperties": false,\n      "required": [\n        "protocol_version",\n        "request_id",\n        "expected_revision"\n      ],\n      "properties": {\n        "protocol_version": {\n          "const": "concours-api-v1",\n          "type": "string"\n        },\n        "request_id": {\n          "type": "string",\n          "pattern": "^[A-Za-z0-9_-]{1,128}$",\n          "minLength": 1,\n          "maxLength": 128,\n          "not": {\n            "pattern": "[^A-Za-z0-9_-]"\n          }\n        },\n        "expected_revision": {\n          "type": "integer",\n          "minimum": 0\n        },\n        "stake": {\n          "type": "integer",\n          "minimum": 25,\n          "maximum": 100\n        }\n      }\n    },\n    "ActCommand": {\n      "type": "object",\n      "additionalProperties": false,\n      "required": [\n        "protocol_version",\n        "request_id",\n        "expected_revision",\n        "action"\n      ],\n      "properties": {\n        "protocol_version": {\n          "const": "concours-api-v1",\n          "type": "string"\n        },\n        "request_id": {\n          "type": "string",\n          "pattern": "^[A-Za-z0-9_-]{1,128}$",\n          "minLength": 1,\n          "maxLength": 128,\n          "not": {\n            "pattern": "[^A-Za-z0-9_-]"\n          }\n        },\n        "expected_revision": {\n          "type": "integer",\n          "minimum": 0\n        },\n        "action": {\n          "type": "string",\n          "enum": [\n            "hit",\n            "hold"\n          ]\n        }\n      }\n    },\n    "CloseCommand": {\n      "type": "object",\n      "additionalProperties": false,\n      "required": [\n        "protocol_version",\n        "request_id",\n        "expected_revision"\n      ],\n      "properties": {\n        "protocol_version": {\n          "const": "concours-api-v1",\n          "type": "string"\n        },\n        "request_id": {\n          "type": "string",\n          "pattern": "^[A-Za-z0-9_-]{1,128}$",\n          "minLength": 1,\n          "maxLength": 128,\n          "not": {\n            "pattern": "[^A-Za-z0-9_-]"\n          }\n        },\n        "expected_revision": {\n          "type": "integer",\n          "minimum": 0\n        }\n      }\n    },\n    "ErrorResponse": {\n      "type": "object",\n      "additionalProperties": false,\n      "required": [\n        "error",\n        "revision"\n      ],\n      "properties": {\n        "error": {\n          "type": "object",\n          "additionalProperties": false,\n          "required": [\n            "code",\n            "message",\n            "request_id"\n          ],\n          "properties": {\n            "code": {\n              "enum": [\n                "invalid_request",\n                "unauthenticated",\n                "session_not_found",\n                "revision_conflict",\n                "invalid_transition",\n                "idempotency_conflict",\n                "daily_quota_exhausted",\n                "active_run_exists",\n                "session_gone",\n                "invalid_payload",\n                "unsupported_version",\n                "rate_limited",\n                "admission_pending",\n                "service_unavailable"\n              ]\n            },\n            "message": {\n              "type": "string"\n            },\n            "request_id": {\n              "type": [\n                "string",\n                "null"\n              ]\n            }\n          }\n        },\n        "revision": {\n          "type": [\n            "integer",\n            "null"\n          ],\n          "minimum": 0\n        }\n      }\n    }\n  },\n  "additionalProperties": false,\n  "properties": {\n    "protocol_version": {\n      "const": "concours-api-v1",\n      "title": "Protocol Version",\n      "type": "string"\n    },\n    "ruleset_id": {\n      "const": "concours-blackjack-a26-v1",\n      "title": "Ruleset Id",\n      "type": "string"\n    },\n    "session_id": {\n      "title": "Session Id",\n      "type": "string"\n    },\n    "hand_id": {\n      "anyOf": [\n        {\n          "type": "string"\n        },\n        {\n          "type": "null"\n        }\n      ],\n      "title": "Hand Id"\n    },\n    "revision": {\n      "title": "Revision",\n      "type": "integer",\n      "minimum": 0\n    },\n    "session_status": {\n      "enum": [\n        "active",\n        "ruin",\n        "truncated",\n        "interrupted",\n        "expired"\n      ],\n      "title": "Session Status",\n      "type": "string"\n    },\n    "end_reason": {\n      "anyOf": [\n        {\n          "enum": [\n            "ruin",\n            "hand_limit",\n            "time_limit",\n            "explicit_close",\n            "idle_timeout",\n            "teacher_invalidated",\n            "account_deleted"\n          ]\n        },\n        {\n          "type": "null"\n        }\n      ]\n    },\n    "hand_status": {\n      "enum": [\n        "ready",\n        "decision",\n        "hand_over"\n      ],\n      "title": "Hand Status",\n      "type": "string"\n    },\n    "bankroll": {\n      "title": "Bankroll",\n      "type": "integer"\n    },\n    "bankroll_before_hand": {\n      "anyOf": [\n        {\n          "type": "integer"\n        },\n        {\n          "type": "null"\n        }\n      ],\n      "title": "Bankroll Before Hand"\n    },\n    "bet_pending": {\n      "title": "Bet Pending",\n      "type": "integer"\n    },\n    "player_cards": {\n      "items": {\n        "$ref": "#/$defs/Card"\n      },\n      "title": "Player Cards",\n      "type": "array"\n    },\n    "player_total": {\n      "anyOf": [\n        {\n          "type": "integer"\n        },\n        {\n          "type": "null"\n        }\n      ],\n      "title": "Player Total"\n    },\n    "player_usable_ace": {\n      "anyOf": [\n        {\n          "type": "boolean"\n        },\n        {\n          "type": "null"\n        }\n      ],\n      "title": "Player Usable Ace"\n    },\n    "dealer_upcard": {\n      "anyOf": [\n        {\n          "$ref": "#/$defs/Card"\n        },\n        {\n          "type": "null"\n        }\n      ]\n    },\n    "dealer_cards": {\n      "items": {\n        "$ref": "#/$defs/Card"\n      },\n      "title": "Dealer Cards",\n      "type": "array"\n    },\n    "dealer_total": {\n      "anyOf": [\n        {\n          "type": "integer"\n        },\n        {\n          "type": "null"\n        }\n      ],\n      "title": "Dealer Total"\n    },\n    "legal_actions": {\n      "items": {\n        "enum": [\n          "hit",\n          "hold"\n        ],\n        "type": "string"\n      },\n      "title": "Legal Actions",\n      "type": "array"\n    },\n    "shoe_id": {\n      "anyOf": [\n        {\n          "type": "string"\n        },\n        {\n          "type": "null"\n        }\n      ],\n      "title": "Shoe Id"\n    },\n    "shoe_reset": {\n      "title": "Shoe Reset",\n      "type": "boolean"\n    },\n    "visible_events": {\n      "items": {\n        "$ref": "#/$defs/Event"\n      },\n      "title": "Visible Events",\n      "type": "array"\n    },\n    "result": {\n      "anyOf": [\n        {\n          "$ref": "#/$defs/Result"\n        },\n        {\n          "type": "null"\n        }\n      ]\n    },\n    "limits": {\n      "$ref": "#/$defs/PublicLimits"\n    },\n    "settled_bankroll": {\n      "type": "integer",\n      "minimum": 0,\n      "description": "500 + somme des gains nets des mains réglées; pas de plafond."\n    }\n  },\n  "required": [\n    "protocol_version",\n    "ruleset_id",\n    "session_id",\n    "hand_id",\n    "revision",\n    "session_status",\n    "end_reason",\n    "hand_status",\n    "bankroll",\n    "bankroll_before_hand",\n    "bet_pending",\n    "player_cards",\n    "player_total",\n    "player_usable_ace",\n    "dealer_upcard",\n    "dealer_cards",\n    "dealer_total",\n    "legal_actions",\n    "shoe_id",\n    "shoe_reset",\n    "visible_events",\n    "result",\n    "limits",\n    "settled_bankroll"\n  ],\n  "title": "Observation concours v1 — réalisation locale",\n  "type": "object",\n  "$schema": "https://json-schema.org/draft/2020-12/schema",\n  "$id": "urn:concours-blackjack-a26:api-v1"\n}\n')


def parse_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('JSON invalide.')
            result[key] = value
        return result

    def finite(value):
        number = float(value)
        if not isfinite(number):
            raise ValueError('JSON invalide.')
        return number

    def reject(value):
        raise ValueError('JSON invalide.')

    try:
        return json.loads(raw, object_pairs_hook=unique, parse_float=finite, parse_constant=reject)
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError('JSON invalide.') from None


def validate(value, definition=None):
    schema = SCHEMA if definition is None else SCHEMA['$defs'][definition]
    if not matches(value, schema):
        raise ValueError('Objet incompatible avec le contrat concours v1.')
    return value


def matches(value, schema):
    if '$ref' in schema:
        return matches(value, SCHEMA['$defs'][schema['$ref'].split('/')[-1]])
    if 'anyOf' in schema:
        return any(matches(value, variant) for variant in schema['anyOf'])
    if 'not' in schema and matches(value, schema['not']):
        return False
    if 'const' in schema and (type(value) is not type(schema['const']) or value != schema['const']):
        return False
    if 'enum' in schema and value not in schema['enum']:
        return False
    kinds = schema.get('type', [])
    kinds = [kinds] if isinstance(kinds, str) else kinds
    if kinds and not any(is_type(value, kind) for kind in kinds):
        return False
    if type(value) is dict:
        properties = schema.get('properties', {})
        if not set(schema.get('required', [])).issubset(value):
            return False
        if schema.get('additionalProperties') is False and not set(value).issubset(properties):
            return False
        return all(matches(item, properties[key]) for key, item in value.items() if key in properties)
    if type(value) is list:
        return all(matches(item, schema['items']) for item in value) if 'items' in schema else True
    if type(value) is str:
        return (len(value) >= schema.get('minLength', 0)
                and len(value) <= schema.get('maxLength', float('inf'))
                and ('pattern' not in schema or re.search(schema['pattern'], value) is not None))
    if type(value) in (int, float):
        return ((type(value) is int or isfinite(value)) and value >= schema.get('minimum', -float('inf'))
                and value <= schema.get('maximum', float('inf'))
                and value > schema.get('exclusiveMinimum', -float('inf'))
                and ('multipleOf' not in schema or value % schema['multipleOf'] == 0))
    return True


def is_type(value, kind):
    return {'object': type(value) is dict, 'array': type(value) is list,
            'string': type(value) is str, 'integer': type(value) is int,
            'number': type(value) in (int, float), 'boolean': type(value) is bool,
            'null': value is None}[kind]


# Source qualifiée : concours_journal.py

"""Journal local sans clé : écriture avant envoi et exclusion interprocessus."""
import json
import os
from pathlib import Path
import tempfile
from time import sleep



def _replace_atomically(source, destination):
    # Windows peut refuser un remplacement pendant un bref partage de fichier.
    # Budget total 620 ms; aucun effacement préalable ni changement de commande.
    delays = iter((0.02, 0.04, 0.08, 0.16, 0.32))
    while True:
        try:
            os.replace(source, destination)
            return
        except PermissionError as error:
            delay = next(delays, None)
            if getattr(error, 'winerror', None) not in (5, 32) or delay is None:
                raise
            sleep(delay)


class Journal:
    def __init__(self, path, origin):
        self.path = Path(path).expanduser().resolve()
        if not self.path.parent.is_dir():
            raise ValueError('Créer le dossier privé du journal avant le lancement.')
        self.origin = origin
        self.lock = self.path.with_suffix(self.path.suffix + '.lock').open('a+b')
        try:
            self._lock()
            self.state = self._load()
        except BaseException:
            self.lock.close()
            raise

    def _lock(self):
        if os.name == 'nt':
            import msvcrt
            self.lock.seek(0, 2)
            if self.lock.tell() == 0:
                self.lock.write(b'0')
                self.lock.flush()
            self.lock.seek(0)
            try:
                msvcrt.locking(self.lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise ValueError('Ce journal est déjà utilisé par un autre client.') from None
        else:
            import fcntl
            try:
                fcntl.flock(self.lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise ValueError('Ce journal est déjà utilisé par un autre client.') from None

    def _load(self):
        empty = {'contract': CONTRACT, 'origin': self.origin, 'session_id': None, 'pending': None}
        if not self.path.exists():
            return empty
        try:
            state = parse_json(self.path.read_bytes())
            if type(state) is not dict or set(state) != set(empty):
                raise ValueError()
            if state['contract'] != CONTRACT or state['origin'] != self.origin:
                raise ValueError()
            if state['session_id'] is not None:
                validate_session_id(state['session_id'])
            if state['pending'] is not None:
                validate_command(state['pending'])
            return state
        except (ValueError, KeyError, TypeError):
            raise ValueError('Journal incompatible ou endommagé : conserver le fichier pour vérification.') from None

    def save(self, state):
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent,
                                             prefix='.bjc-', delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(state, stream, ensure_ascii=True, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            _replace_atomically(temporary, self.path)
            if os.name != 'nt':
                descriptor = os.open(self.path.parent, os.O_RDONLY)
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
            self.state = state
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()

    def close(self):
        self.lock.close()


def validate_session_id(value):
    if type(value) is not str or not value or len(value) > 128 or not all(
            c in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in value):
        raise ValueError('Identifiant de run invalide.')
    return value


def validate_command(command):
    if type(command) is not dict or set(command) != {'operation', 'session_id', 'payload'}:
        raise ValueError('Commande invalide.')
    operation = command['operation']
    definitions = {'create': 'CreateCommand', 'start': 'StartCommand', 'act': 'ActCommand', 'close': 'CloseCommand'}
    if operation not in definitions:
        raise ValueError('Commande invalide.')
    if operation == 'create':
        if command['session_id'] is not None:
            raise ValueError('Commande invalide.')
    else:
        validate_session_id(command['session_id'])
    validate(command['payload'], definitions[operation])
    return command


# Source qualifiée : concours_client.py

"""Cinq appels de transport concours; aucune politique de décision ou d'apprentissage."""
from copy import deepcopy
from http.client import HTTPSConnection, HTTPException
import json
from math import isfinite
import re
import ssl
from time import monotonic, sleep
from urllib.parse import urlsplit


PREFIX = '/api/concours/v1'
MAX_RESPONSE = 1_000_000
# Une seule table lie code, statut et explication; aucun message distant affiché.
ERRORS = {
    'invalid_request': (400, 'Requête JSON refusée.'),
    'unauthenticated': (401, 'Clé invalide ou révoquée. Remplacer la clé puis reprendre la même commande.'),
    'session_not_found': (404, 'Run inaccessible avec ce compte.'),
    'revision_conflict': (409, 'Révision dépassée. Relire la run avant de choisir une nouvelle commande.'),
    'invalid_transition': (409, 'Opération incompatible avec l’état actuel. Relire la run.'),
    'idempotency_conflict': (409, 'Identifiant déjà utilisé pour une autre commande. Vérifier le journal.'),
    'daily_quota_exhausted': (409, 'Quota quotidien épuisé. Consulter le compte ou attendre le jour suivant au Québec.'),
    'active_run_exists': (409, 'Une run est déjà active. Utiliser active_run() puis observe().'),
    'session_gone': (410, 'Fenêtre de reprise terminée. L’ancien identifiant ne recrée aucune tentative.'),
    'invalid_payload': (422, 'Champs ou types refusés par le contrat.'),
    'unsupported_version': (422, 'Version du contrat refusée.'),
    'rate_limited': (429, 'Débit limité. Attendre puis reprendre la même commande.'),
    'admission_pending': (429, 'Admission différée, sans tentative consommée. Reprendre la même commande.'),
    'service_unavailable': (503, 'Incident serveur. État incertain : reprendre exactement la même commande.'),
}


class ConcoursError(Exception):
    def __init__(self, code, *, revision=None, request_id=None, retry_after=None):
        self.code = code
        self.status, message = ERRORS[code]
        self.revision, self.request_id, self.retry_after = revision, request_id, retry_after
        super().__init__(message)


class TransportUncertain(Exception):
    """Aucune confirmation exploitable; le journal reste conservé."""


class ConcoursClient:
    def __init__(self, base_url, token, *, accept_contract, journal_path,
                 timeout=5, max_attempts=2, cafile=None):
        if accept_contract != CONTRACT:
            raise ValueError('Accepter explicitement le contrat concours exact avec CONTRACT.')
        self._origin, self._host, self._port = validate_origin(base_url)
        if type(token) is not str or re.fullmatch(r'[A-Za-z0-9_-]{1,256}', token) is None:
            raise ValueError('Clé API opaque requise.')
        if type(timeout) not in (int, float) or not isfinite(timeout) or not 0 < timeout <= 15:
            raise ValueError('Délai requis : plus de zéro et au plus 15 secondes.')
        if type(max_attempts) is not int or not 1 <= max_attempts <= 5:
            raise ValueError('Entre une et cinq émissions par appel sont permises.')
        self._context = ssl.create_default_context(cafile=cafile)
        self._token, self._timeout, self._max_attempts = token, timeout, max_attempts
        self._journal = Journal(journal_path, self._origin)
        self._closed = False

    def create_session(self, config_ref, model_ref, request_id):
        return self._command('create', None, {'config_ref': config_ref, 'model_ref': model_ref,
                                            'request_id': request_id})

    def start_hand(self, session_id, expected_revision, request_id, *, stake=None):
        payload = {'expected_revision': expected_revision, 'request_id': request_id}
        if stake is not None:
            payload['stake'] = stake
        return self._command('start', session_id, payload)

    def act(self, session_id, action, expected_revision, request_id):
        return self._command('act', session_id, {'action': action, 'expected_revision': expected_revision,
                                               'request_id': request_id})

    def observe(self, session_id):
        validate_session_id(session_id)
        return self._send('GET', PREFIX + '/sessions/' + session_id, None, session_id)

    def close_session(self, session_id, expected_revision, request_id):
        return self._command('close', session_id, {'expected_revision': expected_revision, 'request_id': request_id})

    def active_run(self):
        """Retrouver la run active sans créer de tentative; aucune liste d'archives."""
        return self._send('GET', PREFIX + '/me/active-run', None, None)['session_id']

    @property
    def has_pending(self):
        return self._journal.state['pending'] is not None

    @property
    def last_session_id(self):
        return self._journal.state['session_id']

    def retry_pending(self):
        command = self._journal.state['pending']
        if command is None:
            raise ValueError('Aucune commande incertaine dans ce journal.')
        return self._command(command['operation'], command['session_id'], command['payload'])

    def close(self):
        """Libérer le verrou local; ne termine pas la run distante."""
        if not self._closed:
            self._journal.close()
            self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _command(self, operation, session_id, fields):
        self._ensure_open()
        command = validate_command({'operation': operation, 'session_id': session_id,
                                    'payload': {'protocol_version': PROTOCOL, **deepcopy(fields)}})
        pending = self._journal.state['pending']
        if pending is not None and pending != command:
            raise TransportUncertain('Résoudre la commande précédente avec retry_pending().')
        state = {**self._journal.state, 'pending': command}
        self._journal.save(state)  # Un échec disque interdit tout envoi.
        suffix = {'create': '', 'start': '/hands', 'act': '/actions', 'close': '/close'}[operation]
        path = PREFIX + '/sessions' + (('/' + session_id) if session_id else '') + suffix
        try:
            result = self._send('POST', path, command['payload'], session_id)
        except ConcoursError as error:
            if error.status not in (401, 429, 503):
                self._journal.save({**state, 'pending': None})
            raise
        self._journal.save({**state, 'pending': None, 'session_id': result['session_id']})
        return result

    def _ensure_open(self):
        if self._closed:
            raise ValueError('Client fermé; créer un client avec le même journal pour reprendre.')

    def _send(self, method, path, payload, session_id):
        self._ensure_open()
        raw = json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(',', ':')).encode() if payload else None
        if raw is not None and len(raw) > 8192:
            raise ValueError('Commande trop volumineuse.')
        for attempt in range(self._max_attempts):
            try:
                status, headers, body = self._exchange(method, path, raw)
                return decode_response(status, headers, body, payload, session_id,
                                       active=path.endswith('/me/active-run'))
            except ConcoursError as error:
                if error.status not in (429, 503) or attempt + 1 == self._max_attempts:
                    raise
                if error.retry_after is not None and error.retry_after > 2:
                    raise
                sleep(error.retry_after or 0)
            except (OSError, HTTPException, ValueError, TransportUncertain):
                if attempt + 1 == self._max_attempts:
                    raise TransportUncertain('Réponse absente ou incompatible. Garder le journal et reprendre la même commande.') from None
        raise TransportUncertain('État à vérifier avec le même journal.')

    def _exchange(self, method, path, raw):
        connection = HTTPSConnection(self._host, self._port, timeout=self._timeout, context=self._context)
        deadline = monotonic() + self._timeout
        try:
            connection.connect()
            sock = connection.sock
            sock.settimeout(max(0.001, deadline - monotonic()))
            connection.request(method, path, body=raw,
                               headers={'Authorization': 'Bearer ' + self._token, 'Content-Type': 'application/json',
                                        'Accept': 'application/json', 'Connection': 'close'})
            sock.settimeout(max(0.001, deadline - monotonic()))
            response = connection.getresponse()
            with response:
                chunks = bytearray()
                while len(chunks) <= MAX_RESPONSE:
                    if response.isclosed():
                        if response.length not in (None, 0):
                            raise ValueError('Réponse tronquée.')
                        return response.status, dict(response.getheaders()), bytes(chunks)
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise TimeoutError()
                    sock.settimeout(remaining)
                    block = response.read1(min(65536, MAX_RESPONSE + 1 - len(chunks)))
                    if not block:
                        if response.length not in (None, 0):
                            raise ValueError('Réponse tronquée.')
                        return response.status, dict(response.getheaders()), bytes(chunks)
                    chunks.extend(block)
                raise ValueError('Réponse trop volumineuse.')
        finally:
            connection.close()


def validate_origin(base_url):
    if type(base_url) is not str or any(c.isspace() or ord(c) < 32 for c in base_url):
        raise ValueError('Origine HTTPS explicite requise.')
    try:
        url = urlsplit(base_url)
        if (url.scheme != 'https' or not url.hostname or url.username is not None or url.password is not None
                or url.path not in ('', '/') or '?' in base_url or '#' in base_url or '\\' in base_url):
            raise ValueError()
        parsed_port = url.port
        port = 443 if parsed_port is None else parsed_port
        if not 1 <= port <= 65535:
            raise ValueError()
        return base_url.rstrip('/'), url.hostname, port
    except ValueError:
        raise ValueError('Origine HTTPS sans identifiant, chemin, paramètres ou fragment requise.') from None


def decode_response(status, headers, body, payload, session_id, *, active):
    headers = {key.lower(): value for key, value in headers.items()}
    if headers.get('content-type', '').split(';')[0].strip().lower() != 'application/json':
        raise ValueError('Réponse JSON requise.')
    result = parse_json(body)
    expected_status = 201 if payload is not None and 'config_ref' in payload else 200
    if status == expected_status:
        if active:
            if type(result) is not dict or set(result) != {'session_id'}:
                raise ValueError('Réponse active-run incompatible.')
            if result['session_id'] is not None:
                validate_session_id(result['session_id'])
            return result
        validate(result)
        validate_session_id(result['session_id'])
        if session_id is not None and result['session_id'] != session_id:
            raise ValueError('Run incompatible.')
        return result
    validate(result, 'ErrorResponse')
    error = result['error']
    if error['code'] not in ERRORS or ERRORS[error['code']][0] != status:
        raise ValueError('Erreur incompatible.')
    if error['request_id'] is not None and (payload is None or error['request_id'] != payload['request_id']):
        raise ValueError('Commande incompatible.')
    retry = headers.get('retry-after')
    retry_after = int(retry) if retry is not None and re.fullmatch(r'[0-9]{1,8}', retry) else None
    if status == 429 and retry_after is None:
        retry_after = 3  # Valeur invalide : pas d'attente automatique.
    raise ConcoursError(error['code'], revision=result['revision'], request_id=error['request_id'], retry_after=retry_after)


# --- Interface compatible avec les imports du moteur local. ---
class GameError(ConcoursError):
    @property
    def message(self):
        return str(self)

    def as_dict(self):
        return {'error': {'code':self.code, 'message':self.message,
                          'request_id':self.request_id}, 'revision':self.revision}


class LocalClient(ConcoursClient):
    """Cinq signatures identiques au moteur local; seule la création du client change."""
    def __init__(self, api_key, *, journal_path=None, url=OFFICIAL_URL):
        journal_path = _journal_prive_par_defaut() if journal_path is None else journal_path
        super().__init__(url, api_key, accept_contract=CONTRACT, journal_path=journal_path)

    def resume_session(self):
        """Reprendre dans le main; aucune nouvelle tentative et aucune fin masquée."""
        if self.has_pending:
            session_id = self.retry_pending()['session_id']
        else:
            session_id = self.active_run() or self.last_session_id
        return self.observe(session_id) if session_id is not None else None

    def _send(self, method, path, payload, session_id):
        try:
            return super()._send(method,path,payload,session_id)
        except ConcoursError as error:
            raise GameError(error.code, revision=error.revision, request_id=error.request_id,
                            retry_after=error.retry_after) from None