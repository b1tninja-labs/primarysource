"""Invented Redfish schema files and registries, zipped the way DSP8010 and DSP8011 are. No DMTF text."""

from __future__ import annotations

import io
import json
import zipfile
from typing import Any

BASE = "http://redfish.dmtf.org/schemas/v1/"
PATTERN = {"^([a-zA-Z_][a-zA-Z0-9_]*)?@(odata|Redfish|Message)\\.[a-zA-Z_][a-zA-Z0-9_]*$": {"type": ["string"]}}


def ref(schema: str, name: str) -> dict[str, str]:
    return {"$ref": f"{BASE}{schema}.json#/definitions/{name}"}


MOOD = {
    "enum": ["Calm", "Grumpy", "Sleepy"],
    "enumDescriptions": {"Calm": "The widget is calm.", "Grumpy": "The widget is grumpy.", "Sleepy": "Asleep."},
    "enumLongDescriptions": {"Sleepy": "This value shall indicate the widget is asleep."},
    "enumVersionAdded": {"Sleepy": "v1_3_0"},
    "type": "string",
}
TURN = {
    "enum": ["Left", "Right"],
    "enumDescriptions": {"Left": "Turn to the left.", "Right": "Turn to the right."},
    "type": "string",
}
COMMON = {
    "$id": f"{BASE}Common.json",
    "copyright": "Invented notice.",
    "definitions": {
        "Mood": MOOD,
        "TurnDirection": TURN,
        "Status": {
            "description": "The state of a thing.",
            "properties": {
                "Health": {"description": "How well it is.", "readonly": True, "type": ["string", "null"]}
            },
            "type": "object",
        },
    },
}


def widget(minor: int) -> dict[str, Any]:
    props: dict[str, Any] = {
        "@odata.id": {"type": "string", "readonly": True},
        "Id": {"description": "The identifier.", "readonly": True, "type": "string"},
        "Name": {"description": "The name.", "readonly": True, "type": "string"},
        "Mood": {
            "anyOf": [ref("Common", "Mood"), {"type": "null"}],
            "description": "The mood of the widget.",
            "longDescription": "This property shall contain the mood.",
            "readonly": True,
        },
        "Shade": {
            "$ref": "#/definitions/Shade",
            "description": "The shade of the widget.",
            "readonly": False,
        },
        "Spin": {"$ref": "#/definitions/Spin", "description": "How the widget spins."},
        "Status": ref("Common", "Status") | {"description": "The status of the widget."},
        "Owner": {
            "anyOf": [{"$ref": f"{BASE}odata-v4.json#/definitions/idRef"}, {"type": "object"}],
            "description": "The link to the owner.",
            "readonly": True,
        },
        "Actions": {"$ref": "#/definitions/Actions", "description": "The available actions."},
    }
    if minor >= 1:
        props["Gloss"] = {
            "type": ["integer", "null"],
            "minimum": 0,
            "readonly": False,
            "versionAdded": "v1_1_0",
            "units": "percent",
            "description": "How shiny the widget is.",
        }
    defs: dict[str, Any] = {
        "Shade": {
            "enum": ["Teal", "Plum"],
            "enumDescriptions": {"Teal": "Blue-green.", "Plum": "Purple."},
            "type": "string",
        },
        "Spin": {
            "description": "A spin.",
            "properties": {
                "Rate": {"type": ["number", "null"], "readonly": False, "description": "Turns per second."},
                "Direction": {
                    "anyOf": [ref("Common", "TurnDirection"), {"type": "null"}],
                    "description": "Which way.",
                },
            },
            "required": ["Rate"],
            "type": "object",
        },
        "Actions": {
            "properties": {"#Widget.Twirl": {"$ref": "#/definitions/Twirl"}},
            "type": "object",
        },
        "Twirl": {
            "description": "This action twirls the widget.",
            "longDescription": "This action shall twirl the widget.",
            "parameters": {
                "Turns": {"type": "integer", "description": "How many turns.", "requiredParameter": True},
                "Way": ref("Common", "TurnDirection") | {"description": "The way to turn."},
            },
            "type": "object",
        },
        "Widget": {
            "description": "The `Widget` schema represents an invented widget.",
            "longDescription": "This resource shall represent a widget.",
            "properties": props,
            "required": ["@odata.id", "Id", "Name"],
            "type": "object",
        },
    }
    return {
        "$id": f"{BASE}Widget.v1_{minor}_0.json",
        "$ref": "#/definitions/Widget",
        "copyright": "Invented notice.",
        "release": "9999.1",
        "definitions": defs,
    }


WIDGET_ROOT = {
    "$id": f"{BASE}Widget.json",
    "copyright": "Invented notice.",
    "definitions": {"Widget": {"anyOf": [{"$ref": f"{BASE}odata-v4.json#/definitions/idRef"}], "description": "old"}},
}
COLLECTION = {
    "$id": f"{BASE}WidgetCollection.json",
    "definitions": {
        "WidgetCollection": {
            "description": "A collection of widgets.",
            "properties": {
                "@odata.id": {"type": "string"},
                "Members": {"description": "The widgets.", "type": "array", "items": ref("Widget", "Widget")},
            },
            "type": "object",
        }
    },
}


def registry(version: str, extra: str = "") -> dict[str, Any]:
    return {
        "@Redfish.License": "Creative Commons Attribution 4.0 License.",
        "Id": f"Toy.{version}",
        "Name": "Toy Message Registry",
        "Description": "Invented messages.",
        "RegistryPrefix": "Toy",
        "RegistryVersion": version,
        "Release": "9999.1",
        "Messages": {
            "WidgetBroken": {
                "Description": "A widget broke at an invented place.",
                "Message": "The widget %1 broke.",
                "MessageSeverity": "Critical",
                "NumberOfArgs": 1,
                "ParamTypes": ["string"],
                "Resolution": "Replace the widget." + extra,
            }
        },
    }


def schema_zip() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        prefix = "DSP9999_9999.1/json-schema/"
        z.writestr(prefix + "Common.json", json.dumps(COMMON))
        z.writestr(prefix + "Widget.json", json.dumps(WIDGET_ROOT))
        for minor in (0, 1, 2):
            z.writestr(prefix + f"Widget.v1_{minor}_0.json", json.dumps(widget(minor)))
        z.writestr(prefix + "Widget.v1_0_1.json", json.dumps(widget(0)))
        z.writestr(prefix + "WidgetCollection.json", json.dumps(COLLECTION))
        z.writestr("DSP9999_9999.1/openapi/Widget.yaml", "not read")
    return out.getvalue()


def registry_zip() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("Toy.1.0.0.json", json.dumps(registry("1.0.0")))
        z.writestr("Toy.1.10.0.json", json.dumps(registry("1.10.0", " Then retry.")))
        z.writestr("Toy.1.9.0.json", json.dumps(registry("1.9.0")))
        z.writestr("DSP9998_9999.1.pdf", b"%PDF")
    return out.getvalue()
