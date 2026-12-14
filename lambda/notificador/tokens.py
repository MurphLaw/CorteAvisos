"""Tokens firmados de confirmación y baja (specs/02-arquitectura.md, sección "Tokens").

Formato: <carga>.<firma>, ambos en base64url sin relleno. La carga es JSON con p (propósito),
e (correo), y solo para confirmar, b (barrios) y t (emitido, segundos epoch). La firma es
HMAC-SHA256 de la carga en base64url.

Copia de app/tokens.py para la Lambda (F03, CA-03.13): la Lambda no puede importar app/
(CA-00.8, CA-00.17). Si cambia el formato, cambian las dos copias; la prueba
tests/notificador/test_tokens_interop.py falla si se separan.
"""

import base64
import binascii
import hashlib
import hmac
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

CONFIRMAR = "confirmar"
BAJA = "baja"
VIGENCIA_CONFIRMACION = timedelta(hours=48)
_BASE64URL = re.compile(r"^[A-Za-z0-9_-]+$")


class TokenInvalido(Exception):
    """Token alterado, vencido, con otro propósito, de otra clave o malformado (CA-01.10)."""


@dataclass(frozen=True)
class Carga:
    proposito: str
    email: str
    barrios: list[str] = field(default_factory=list)
    emitido: datetime | None = None


def _b64url(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode("ascii")


def _de_b64url(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def _firma(clave: bytes, carga_b64: str) -> str:
    return _b64url(hmac.new(clave, carga_b64.encode("ascii"), hashlib.sha256).digest())


def _firmar(clave: bytes, carga: dict) -> str:
    carga_b64 = _b64url(json.dumps(carga, separators=(",", ":")).encode("utf-8"))
    return f"{carga_b64}.{_firma(clave, carga_b64)}"


def firmar_confirmacion(clave: bytes, email: str, barrios: list[str], ahora: datetime) -> str:
    """El correo debe venir normalizado; quien firma no lo cambia."""
    return _firmar(clave, {"p": CONFIRMAR, "e": email, "b": barrios, "t": int(ahora.timestamp())})


def firmar_baja(clave: bytes, email: str) -> str:
    return _firmar(clave, {"p": BAJA, "e": email})


def verificar(clave: bytes, token: str, proposito: str, ahora: datetime) -> Carga:
    """Devuelve la carga si el token es válido para ese propósito; si no, lanza TokenInvalido."""
    partes = token.split(".")
    if len(partes) != 2 or not all(_BASE64URL.match(p) for p in partes):
        raise TokenInvalido("formato")
    carga_b64, firma_b64 = partes
    # Primero la firma: nada de la carga se interpreta si no la firmamos nosotros.
    if not hmac.compare_digest(firma_b64, _firma(clave, carga_b64)):
        raise TokenInvalido("firma")

    try:
        carga = json.loads(_de_b64url(carga_b64).decode("utf-8"))
    except (binascii.Error, UnicodeDecodeError, ValueError) as error:
        raise TokenInvalido("carga") from error
    if not isinstance(carga, dict) or carga.get("p") != proposito:
        raise TokenInvalido("propósito")
    email = carga.get("e")
    if not isinstance(email, str):
        raise TokenInvalido("correo")
    if proposito == BAJA:
        return Carga(proposito=BAJA, email=email)

    barrios, emitido = carga.get("b"), carga.get("t")
    if not isinstance(barrios, list) or not all(isinstance(b, str) for b in barrios):
        raise TokenInvalido("barrios")
    # bool es subclase de int en Python; no es una fecha válida.
    if not isinstance(emitido, int) or isinstance(emitido, bool):
        raise TokenInvalido("emisión")
    try:
        emitido_en = datetime.fromtimestamp(emitido, tz=UTC)
    except (OverflowError, OSError, ValueError) as error:
        raise TokenInvalido("emisión fuera de rango") from error
    if ahora - emitido_en >= VIGENCIA_CONFIRMACION:
        raise TokenInvalido("vencido")
    return Carga(proposito=CONFIRMAR, email=email, barrios=barrios, emitido=emitido_en)
