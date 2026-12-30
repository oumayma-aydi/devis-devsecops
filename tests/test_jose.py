"""Tests de python-jose, avant et après la mise à jour (branche de démo)."""

import pytest
from jose import jwt
from jose.exceptions import JOSEError, JWTError

SECRET = "mot-de-passe-de-test"

# Clé PUBLIQUE créée pour ce test. Tout le monde peut la connaître : ce n'est pas un secret.
CLE_PUBLIQUE = (
    "ecdsa-sha2-nistp256 AAAAE2VjZHNhLXNoYTItbmlzdHAyNTYAAAAIbmlz"
    "dHAyNTYAAABBBL15pmLpkXwDLJi4Fkr+pGITZcKPLfKD8UZQ3chZDTTnygsWJl8mGHv9URWXrzu5KOWsJOKzMuv7PvYNZfg+KRM="
)


def test_jeton_normal():
    """La fonction de base marche : créer un jeton, puis le relire."""
    jeton = jwt.encode({"user": "ouma"}, SECRET, algorithm="HS256")
    assert jwt.decode(jeton, SECRET, algorithms=["HS256"]) == {"user": "ouma"}


def test_jeton_modifie_refuse():
    """Un jeton signé avec un autre secret est refusé."""
    jeton = jwt.encode({"user": "ouma"}, "autre-secret", algorithm="HS256")
    with pytest.raises(JWTError):
        jwt.decode(jeton, SECRET, algorithms=["HS256"])


def test_cle_publique_refusee_comme_secret():
    """CVE-2024-33663 : une clé publique ne doit jamais servir de secret."""
    with pytest.raises(JOSEError, match="should not be used"):
        jwt.encode({"user": "admin"}, CLE_PUBLIQUE, algorithm="HS256")
