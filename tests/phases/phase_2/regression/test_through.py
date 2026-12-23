"""Stage C: earlier recording checks still hold when F-REC is present."""

from capture_kit.recordings import clock_problems, identity_problems, load_recording

from tests.phases.phase_2.integration.conftest import RECORDING_NAMES


def test_phase_0_recording_checks_still_hold(frec):
    for name in RECORDING_NAMES:
        loaded = load_recording(frec / name)
        assert clock_problems(loaded) == []
        assert identity_problems(loaded) == []
        assert loaded.snapshots
