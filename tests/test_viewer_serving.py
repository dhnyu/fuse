"""Serving policy fails closed without killing or choosing fallback ports."""

import importlib.util
from pathlib import Path
from unittest.mock import patch
import pytest

spec = importlib.util.spec_from_file_location(
    "serving", Path(__file__).resolve().parents[1] / "scripts/serve_s10_viewer.py"
)
serving = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serving)


def args(root=None):
    return [
        "python",
        "-u",
        "-m",
        "http.server",
        "8765",
        "--bind",
        "127.0.0.1",
        "--directory",
        str(root or serving.ROOT),
    ]


def test_exact_command():
    assert serving.command_root(args()) == serving.ROOT
    for bad in [
        args()[:5],
        ["node"] + args()[1:],
        [x.replace("8765", "8766") for x in args()],
        [x.replace("127.0.0.1", "0.0.0.0") for x in args()],
    ]:
        assert serving.command_root(bad) is None


def test_free_and_unknown_listener():
    with patch.object(serving.subprocess, "check_output", return_value=""):
        assert serving.listener() is None
        with pytest.raises(RuntimeError, match="no listener"):
            serving.verify_http()
    with patch.object(
        serving.subprocess, "check_output", return_value="LISTEN 0 5 127.0.0.1:8765 0.0.0.0:*"
    ):
        with pytest.raises(RuntimeError, match="unknown"):
            serving.listener()


@pytest.mark.parametrize("command", [args(serving.ROOT.parent / "viewer_old"), ["node", "unrelated.js"]])
def test_other_listener_is_never_replaced(command):
    with (
        patch.object(serving.subprocess, "check_output", return_value="LISTEN pid=123"),
        patch.object(Path, "read_bytes", return_value=("\0".join(command) + "\0").encode()),
    ):
        with pytest.raises(RuntimeError, match="BLOCKED"):
            serving.listener()


def test_config_mismatch_rejected():
    from io import BytesIO

    with (
        patch.object(serving, "listener", return_value={"pid": 123}),
        patch.object(serving, "urlopen", return_value=BytesIO(b"{}")),
        patch.object(Path, "read_bytes", return_value=b"different"),
    ):
        with pytest.raises(RuntimeError, match="differs"):
            serving.verify_http()


def test_active_publication_requires_matching_validation_pins(tmp_path):
    import json
    import hashlib

    root = tmp_path / "viewer"
    root.mkdir()
    (root / "config.json").write_text('{"palette":"official"}')
    selection = tmp_path / "selected.json"
    selection.write_text(
        json.dumps(
            {
                "root": str(root),
                "validation_pins": {
                    "config.json": hashlib.sha256((root / "config.json").read_bytes()).hexdigest()
                },
            }
        )
    )
    with patch.object(serving, "PUBLICATION_CONFIG", selection):
        assert serving.active_root() == root
        (root / "config.json").write_text("changed")
        with pytest.raises(RuntimeError, match="pin mismatch"):
            serving.active_root()


def test_missing_publication_selection_preserves_scientific_baseline(tmp_path):
    with patch.object(serving, "PUBLICATION_CONFIG", tmp_path / "absent.json"):
        assert serving.active_root() == serving.ORIGINAL_ROOT
