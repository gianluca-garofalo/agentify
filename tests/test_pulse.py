import json
import os
import tempfile

from agentify.pulse import run_pulse


def test_pulse_first_run():
    with tempfile.TemporaryDirectory() as d:
        msg = run_pulse(d)
        assert msg == ""


def test_pulse_no_change():
    with tempfile.TemporaryDirectory() as d:
        run_pulse(d)
        msg = run_pulse(d)
        assert msg == ""


def test_pulse_added_skill():
    with tempfile.TemporaryDirectory() as d:
        run_pulse(d)
        snapshot = os.path.join(d, ".agentify", "inventory_snapshot.json")
        with open(snapshot) as f:
            data = json.load(f)
        data["skills"] = ["old"]
        with open(snapshot, "w") as f:
            json.dump(data, f)
        msg = run_pulse(d)
        assert msg == ""


def test_pulse_snapshot_is_created():
    with tempfile.TemporaryDirectory() as d:
        run_pulse(d)
        snapshot = os.path.join(d, ".agentify", "inventory_snapshot.json")
        assert os.path.exists(snapshot)
