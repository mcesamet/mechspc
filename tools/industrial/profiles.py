"""Operator-controlled connection settings, kept separate from recorded source data."""

import os
from pathlib import Path
import ssl

from .mapping import fields, label, parse, require


def local_file(directory, name):
    relative = Path(label(name, 512))
    path = (directory / relative).resolve()
    require(not relative.is_absolute() and path.is_relative_to(directory) and path.is_file(),
            "Expected a file within the profile directory")
    return path


def mqtt_options(directory, source, profile):
    fields(profile, "host port", "ca client_certificate client_key username")
    require(source["tls"] and profile["host"] == source["host"] and profile["port"] == source["port"],
            "MQTT profile does not match the TLS broker")
    ca = local_file(directory, profile["ca"]) if "ca" in profile else None
    context = ssl.create_default_context(cafile=ca)
    prefix = "MECHSPC_" + source["profile"]
    if "client_certificate" in profile or "client_key" in profile:
        context.load_cert_chain(
            local_file(directory, profile.get("client_certificate")),
            local_file(directory, profile.get("client_key")),
            password=os.environ.get(prefix + "_KEY_PASSWORD", ""),
        )
    options = {"tls_context": context}
    if "username" in profile:
        password = os.environ.get(prefix + "_MQTT_PASSWORD")
        require(password, "Missing MQTT password environment variable")
        options.update(username=label(profile["username"], 256), password=password)
    return options


def opcua_options(directory, source, profile):
    fields(profile, "endpoint application_uri client_certificate client_key server_certificate")
    require(profile["endpoint"] == source["endpoint"], "OPC UA profile does not match the endpoint")
    return {
        "application_uri": label(profile["application_uri"], 512),
        "security": {
            "certificate": local_file(directory, profile["client_certificate"]),
            "private_key": local_file(directory, profile["client_key"]),
            "private_key_password": os.environ.get("MECHSPC_" + source["profile"] + "_KEY_PASSWORD"),
            "server_certificate": local_file(directory, profile["server_certificate"]),
        },
    }


def connections(sources, path):
    names = {s["profile"] for s in sources.values() if "profile" in s}
    if not names:
        require(path is None, "No source selects a profile")
        return {}
    require(path is not None, "Selected connections require --profiles")
    with path.open("rb") as f:
        data = f.read(65_537)
        require(len(data) <= 65_536, "Profile document exceeds 64 KiB")
    doc = parse(data.decode("utf-8"))
    fields(doc, "format profiles")
    profiles = doc["profiles"]
    require(doc["format"] == "mechspc.profiles/1" and isinstance(profiles, dict)
            and names <= profiles.keys(), "Missing or invalid connection profile")
    directory = path.resolve().parent
    options = {}
    for device, source in sources.items():
        if "profile" not in source:
            continue
        try:
            build = {"mqtt": mqtt_options, "opcua": opcua_options}[source["protocol"]]
            options[device] = build(directory, source, profiles[source["profile"]])
        except (ValueError, OSError, RuntimeError) as exc:
            raise ValueError(f'Check connection profile {source["profile"]} and its local files') from exc
    return options
