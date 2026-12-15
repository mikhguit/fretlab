import json

import mido

from app.schemas import AnalysisResult, BarInfo, ChordEvent, DrumEvent, EngineInfo, KeyInfo, LyricLine, NoteEvent, TrackInfo
from app.analysis.pipeline import _build_guitar, _build_lead, _build_rhythm
from app.backing import build_backing
from app.tab.chord_sheet import build_sheet
from app.tab.lyrics_edit import update_lyrics
from app.tab.render import render_all, score_to_alphatex


def make_result(tmp_path):
    bars = [
        BarInfo(index=0, start=0.0, end=2.0, chord="Am", degree="i", section="A"),
        BarInfo(index=1, start=2.0, end=4.0, chord="F", degree="VI", section="A"),
    ]
    rhythm = TrackInfo(
        id="rhythm", name="Rhythm Guitar", name_ru="Ритм-гитара",
        instrument="acoustic_guitar", midi_program=25, channel=0,
        tuning=["E4", "B3", "G3", "D3", "A2", "E2"], role="rhythm",
        notes=[
            NoteEvent(start=0.0, duration=0.3, pitch=45, string=5, fret=0),
            NoteEvent(start=0.0, duration=0.3, pitch=52, string=4, fret=2),
            NoteEvent(start=0.0, duration=0.3, pitch=57, string=3, fret=2),
            NoteEvent(start=0.0, duration=0.3, pitch=60, string=2, fret=1),
            NoteEvent(start=0.0, duration=0.3, pitch=64, string=1, fret=0),
        ],
    )
    drums = TrackInfo(
        id="drums", name="Drums", name_ru="Барабаны", instrument="percussion",
        midi_program=0, channel=9, role="drums",
        drums=[DrumEvent(start=0.0, articulation="KickHit", midi=36),
               DrumEvent(start=1.0, articulation="SnareHit", midi=38)],
    )
    return AnalysisResult(
        id="test", title="Test Song", artist="Unit", duration=4.0, tempo=120,
        time_signature=4, key=KeyInfo(tonic="A", mode="minor", label="A minor"),
        engines=EngineInfo(chords="dsp", notes="dsp", stems="none", drums="dsp"),
        chords=[ChordEvent(start=0.0, end=2.0, label="Am", root="A", quality="min", degree="i")],
        bars=bars, sections=[], tracks=[rhythm, drums],
        lyrics=[LyricLine(start=0.0, end=2.0, text="Тестовая строка")],
        lyrics_language="ru",
        created_at="2026-01-01T00:00:00+00:00",
    )


def test_alphatex_structure(tmp_path):
    r = make_result(tmp_path)
    tex = score_to_alphatex(r, r.bars)
    assert '\\track ("Rhythm Guitar" "R.Gtr")' in tex
    assert "instrument percussion" in tex
    assert "\\articulation defaults" in tex
    assert '{ch "Am"}' in tex
    assert "KickHit" in tex


def test_chord_sheet(tmp_path):
    r = make_result(tmp_path)
    r.sheet = build_sheet(r)
    assert r.sheet and r.sheet[0].chord_line.startswith("Am")
    files = render_all(r, r.bars, tmp_path)
    assert "Am" in files["sheet"].read_text(encoding="utf-8")


def test_muscriptor_guitar_track():
    from app.analysis.beats import BeatGrid
    from app.schemas import NoteEvent

    import numpy as np
    grid = BeatGrid(tempo=120.0, beats=np.array([0.0, 0.5, 1.0, 1.5]),
                    downbeats=np.array([0.0]), bars=[(0.0, 2.0)], time_signature=4)
    notes = [
        NoteEvent(start=0.0, duration=0.4, pitch=52, velocity=90, source="muscriptor"),
        NoteEvent(start=0.0, duration=0.4, pitch=59, velocity=90, source="muscriptor"),
        NoteEvent(start=0.5, duration=0.4, pitch=55, velocity=90, source="muscriptor"),
        NoteEvent(start=0.5, duration=0.4, pitch=60, velocity=90, source="muscriptor"),
        NoteEvent(start=1.0, duration=0.4, pitch=57, velocity=90, source="muscriptor"),
        NoteEvent(start=1.0, duration=0.4, pitch=64, velocity=90, source="muscriptor"),
    ]
    track = _build_guitar(notes, grid, 2.0)
    assert track is not None
    assert len(track.notes) >= 6
    assert all(n.string and n.fret is not None for n in track.notes)


def test_capo_and_tuning_applied():
    import numpy as np
    from app.analysis.beats import BeatGrid
    from app.schemas import NoteEvent

    r = make_result(None)
    grid = BeatGrid(tempo=120.0, beats=np.array([0.0, 0.5, 1.0, 1.5]),
                    downbeats=np.array([0.0]), bars=[(0.0, 2.0)], time_signature=4)
    no_capo = _build_rhythm(r.bars, grid, [], "standard", 0, None, tuning="standard")
    with_capo = _build_rhythm(r.bars, grid, [], "standard", 2, None, tuning="standard")
    assert with_capo.capo == 2
    assert with_capo.notes and no_capo.notes
    # sounding pitch stays the same; the shape/string changes under the capo
    assert with_capo.notes[0].pitch == no_capo.notes[0].pitch
    assert (with_capo.notes[0].fret, with_capo.notes[0].string) != (no_capo.notes[0].fret, no_capo.notes[0].string)
    lead = _build_lead([NoteEvent(start=0.0, duration=0.4, pitch=70, velocity=90)],
                       r.bars, grid, "drop_d", 2.0, capo=2)
    assert lead is not None and lead.capo == 2
    assert lead.tuning[-1].startswith("D")


def test_backing_styles():
    r = make_result(None)
    for style in ("blues", "rock", "metal", "jazz", "ballad"):
        data = build_backing(r, style, bars_count=8, tempo=120, use_song_chords=True)
        assert data["style"] == style
        assert data["bars"] == 8
        assert "\\track" in data["alphatex"]
        assert "Drums" in data["alphatex"]


def test_update_lyrics(tmp_path):
    r = make_result(tmp_path)
    r.sheet = build_sheet(r)
    (tmp_path / "analysis.json").write_text(json.dumps(r.model_dump(), ensure_ascii=False), encoding="utf-8")
    result = update_lyrics(tmp_path, [LyricLine(start=0.0, end=2.0, text="Исправленная строка")])
    assert result.lyrics[0].text == "Исправленная строка"
    assert "Исправленная строка" in (tmp_path / "chords_with_lyrics.txt").read_text(encoding="utf-8")
    assert "Исправленная строка" in (tmp_path / "lyrics.lrc").read_text(encoding="utf-8")


def test_gp5_export(tmp_path):
    import guitarpro as gp

    r = make_result(tmp_path)
    r.sheet = build_sheet(r)
    files = render_all(r, r.bars, tmp_path)
    assert "gp5" in files and files["gp5"].exists()
    song = gp.parse(str(files["gp5"]))
    assert song.title
    assert len(song.tracks) >= 1
    assert any(b.notes for t in song.tracks for m in t.measures for v in m.voices for b in v.beats)


def test_midi_cyrillic_title(tmp_path):
    r = make_result(tmp_path)
    r.title = "05 Бытуха"
    files = render_all(r, r.bars, tmp_path)
    mid = mido.MidiFile(files["midi"])
    assert mid.length >= 0


def test_render_all_and_midi(tmp_path):
    r = make_result(tmp_path)
    files = render_all(r, r.bars, tmp_path)
    assert files["alphatex"].exists()
    assert files["midi"].exists()
    assert files["chords_txt"].exists()
    assert files["musicxml"].exists()
    assert files["lrc"].exists() and files["srt"].exists()
    assert files["sheet"].exists() and files["chordpro"].exists()
    assert "Am" in files["sheet"].read_text(encoding="utf-8")
    assert "[Am]" in files["chordpro"].read_text(encoding="utf-8")
    assert "Тестовая строка" in files["lrc"].read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:02,000" in files["srt"].read_text(encoding="utf-8")
    import xml.etree.ElementTree as ET
    assert ET.parse(files["musicxml"]).getroot().tag == "score-partwise"
    mid = mido.MidiFile(files["midi"])
    names = [m.name for t in mid.tracks for m in t if m.type == "track_name"]
    assert "Rhythm Guitar" in names and "Drums" in names
