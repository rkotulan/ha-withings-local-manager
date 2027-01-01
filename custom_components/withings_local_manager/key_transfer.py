"""Admin-only delivery of a device credential to ESP32, with an HA-side backup.

The minted or entered key is sealed for the node and also kept encrypted at rest
in HA's private store, so a replaced or reset ESP can be re-provisioned with the
same key (restore) without re-pairing the scale.
"""

import asyncio
import base64
import os
import re
import time
from uuid import uuid4

import voluptuous as vol
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from homeassistant.components import websocket_api

from .const import DOMAIN
from .model import Invalid, require
from .scales import selected


async def key_status(bridge):
    info = bridge.info
    if not info or tuple(map(int, info["version"].split("."))) < (0, 15, 0):
        return "unsupported"
    result = await bridge.call("key_status")
    if result in ("missing", "firmware", "stored", "storage_error", "disabled"):
        return result
    return "unsupported"


def _prepare():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = private.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private, base64.b64encode(public).decode("ascii")


def _wrap(key, psk, address, identity):
    # Seal the 32-byte association key for NVS under a node-bound wrapping key.
    # WebSocket messages, ESPHome service arguments and NVS hold only ciphertext.
    require(re.fullmatch(rb"[!-~]{32}", key), "key_format")
    secret = base64.b64decode(psk, validate=True)
    require(len(secret) == 32 and any(secret), "proxy")
    wrapping = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"withings_local_manager/nvs/v1",
    ).derive(secret)
    nonce = os.urandom(12)
    aad = f"wlm/v1|{address}|{identity}".encode("ascii")
    return (nonce + AESGCM(wrapping).encrypt(nonce, key, aad)).hex()


def _open(private, envelope, psk, address, identity):
    # Decrypt the browser envelope to the key and seal it for the node. The
    # plaintext key is returned so HA can keep an encrypted-at-rest backup that
    # survives an ESP swap; it is never placed in events, states or traces.
    try:
        key = private.decrypt(
            base64.b64decode(envelope, validate=True),
            padding.OAEP(
                mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None
            ),
        )
        return key, _wrap(key, psk, address, identity)
    except Invalid:
        raise
    except (ValueError, TypeError):
        raise Invalid("key_format") from None


def _reseal(key, psk, address, identity):
    # Re-seal a key HA already holds (restore to a replaced or reset ESP).
    try:
        return _wrap(key, psk, address, identity)
    except Invalid:
        raise
    except (ValueError, TypeError):
        raise Invalid("key_format") from None


def _expire(runtime, token):
    if runtime.get("key_offer", {}).get("token") == token:
        runtime.pop("key_offer", None)


async def transfer(hass, runtime, connection, msg):
    bridge = runtime["bridge"]
    require(bridge and msg["revision"] == runtime["state"]["revision"], "stale")
    require(
        not bridge.data["pending"] and not bridge.data.get("screens_unconfirmed"),
        "pending",
    )
    status, _, _, _ = await bridge.permissions()
    require(
        status[1]
        in ("idle", "ack", "cancelled", "stopped", "expired", "refused", "rejected")
        and status[2] not in ("pin", "pairing", "verifying"),
        "pending",
    )
    source = await key_status(bridge)
    require(source not in ("unsupported", "disabled"), "disabled")
    address, identity = bridge.info["address"], bridge.info["identity"]
    target = (bridge.data["node"], address, identity)
    require(msg["node"] == target[0], "wrong_scale")
    if msg["action"] == "restore":
        # Re-deliver the backed-up key to a replaced or reset ESP without any
        # browser round-trip. The scale keeps its association key across ESP
        # swaps, so the new node only needs the same key HA already holds.
        key = bridge.data.get("association_key")
        require(key and source in ("missing", "storage_error"), "disabled")
        require(msg.get("confirmed") is True, "invalid")
        _, _, psk = bridge.encrypted_peer()
        payload = await hass.async_add_executor_job(
            _reseal, bytes.fromhex(key), psk, address, identity
        )
        result = await bridge.call("key_save", address, payload)
        require(result != "busy", "busy_proxy")
        require(result == "stored", "key_storage")
        bridge.preview = None
        return {"source": "stored"}
    if msg["action"] == "prepare":
        private, public = await hass.async_add_executor_job(_prepare)
        token = uuid4().hex
        runtime["key_offer"] = {
            "token": token,
            "private": private,
            "owner": connection,
            "target": target,
            "until": time.monotonic() + 60,
        }
        asyncio.get_running_loop().call_later(60, _expire, runtime, token)
        return {"token": token, "public": public}

    offer = runtime.get("key_offer")
    require(
        offer
        and offer["owner"] is connection
        and offer["target"] == target
        and offer["token"] == msg.get("token")
        and offer["until"] > time.monotonic(),
        "stale",
    )
    runtime.pop("key_offer")
    require(
        msg.get("confirmed") is True and len(msg.get("envelope", "")) == 344, "invalid"
    )
    _, _, psk = bridge.encrypted_peer()
    key, payload = await hass.async_add_executor_job(
        _open, offer["private"], msg["envelope"], psk, address, identity
    )
    # Do not retry an uncertain write. A subsequent status request is read-only.
    result = await bridge.call("key_save", address, payload)
    require(result != "busy", "busy_proxy")
    require(result == "stored", "key_storage")
    # Keep an encrypted-at-rest backup in HA's private store, at the same
    # protection level as the node access code, so an ESP swap needs no
    # re-pairing. Only after the node confirmed the write.
    await bridge.commit({**bridge.data, "association_key": key.hex()})
    bridge.preview = None
    return {"source": "stored"}


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/association",
        vol.Optional("scale"): str,
        vol.Required("action"): vol.In(("prepare", "save", "restore")),
        vol.Required("revision"): str,
        vol.Required("node"): str,
        vol.Optional("token"): str,
        vol.Optional("envelope"): str,
        vol.Optional("confirmed"): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_association(hass, connection, msg):
    runtime = selected(hass, msg)
    try:
        require(runtime, "offline")
        async with runtime["lock"]:
            require(selected(hass, msg) is runtime, "offline")
            reply = await transfer(hass, runtime, connection, msg)
    except Invalid as err:
        connection.send_error(msg["id"], str(err), "Association key operation rejected")
    except Exception:  # noqa: BLE001 - never include private arguments in errors
        connection.send_error(msg["id"], "proxy", "Association key delivery unverified")
    else:
        connection.send_result(msg["id"], reply)
