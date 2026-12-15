import hashlib, json


def sha(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def identity(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def effective(study, name):
    value = json.loads((study / name / "effective_configuration.json").read_text())
    while "parent_configuration" in value:
        value = value["parent_configuration"]
    return value["routed"]
