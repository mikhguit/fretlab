from app.tab.fretboard import (
    COMMON_SHAPES, TUNINGS, assign_mono, chord_voicings, tuning_names, voicing_notes,
)


def test_tunings():
    assert TUNINGS["standard"] == [40, 45, 50, 55, 59, 64]
    assert tuning_names("standard") == ["E4", "B3", "G3", "D3", "A2", "E2"]
    assert tuning_names("bass_standard") == ["G2", "D2", "A1", "E1"]


def test_common_shapes_are_found():
    for (root, quality), shape in COMMON_SHAPES.items():
        vs = chord_voicings(root, quality, limit=3)
        assert vs, (root, quality)
        assert shape == vs[0]["frets_low_to_high"]


def test_voicing_notes_pitches():
    for string, fret, pitch in voicing_notes([-1, 0, 2, 2, 1, 0]):
        assert pitch == TUNINGS["standard"][string] + fret


def test_assign_mono_valid():
    fingers = assign_mono([64, 67, 69, 72, 69, 67, 64, 60])
    assert len(fingers) == 8
    for f in fingers:
        assert f is not None
        assert 0 <= f.fret <= 19
        assert 0 <= f.string < 6
