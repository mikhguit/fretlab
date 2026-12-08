from app.theory import (
    capo_suggestions, chord_label, estimate_key_from_chords, parse_harte,
    prefer_flats, roman_numeral,
)


def test_parse_simple_and_harte():
    assert chord_label(parse_harte("Am7")) == "Am7"
    assert chord_label(parse_harte("C:maj7")) == "Cmaj7"
    assert chord_label(parse_harte("F#:hdim7")) == "F#m7b5"
    assert chord_label(parse_harte("Bb")) == "A#"
    assert parse_harte("N") is None


def test_bass_inversion():
    c = parse_harte("C:maj/E")
    assert c is not None
    assert chord_label(c) == "C/E"


def test_key_detection_c_major():
    chords = [(2.0, parse_harte(x)) for x in ("C", "G", "Am", "F", "C", "G", "F", "C")]
    tonic, mode, conf = estimate_key_from_chords(chords)
    assert (tonic, mode) == (0, "major")
    assert 0 <= conf <= 1


def test_roman_numerals():
    tonic, mode = 9, "minor"
    assert roman_numeral(parse_harte("Am"), tonic, mode) == "i"
    assert roman_numeral(parse_harte("F"), tonic, mode) == "VI"
    assert roman_numeral(parse_harte("E7"), tonic, mode) == "V7"


def test_flats_and_capo():
    assert prefer_flats(5, "major") is True
    assert prefer_flats(0, "major") is False
    sugg = capo_suggestions(0, "major")
    assert 0 <= sugg[0]["capo"] <= 7
    assert all("shape_key" in s for s in sugg)
