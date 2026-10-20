import pytest

from srt_translate import cli, resync, srtio

LINES = [f"This is spoken line number {i} of the film." for i in range(40)]


def make_srt(starts, texts=LINES, eol="\n", bom=False):
    blocks = [f"{i + 1}{eol}{resync.format_time(s)} --> {resync.format_time(s + 1.5)}{eol}{t}{eol}"
              for i, (s, t) in enumerate(zip(starts, texts))]
    data = eol.join(blocks).encode("utf-8")
    return (srtio.UTF8_BOM if bom else b"") + data


def starts_of(path):
    return [resync.cue_span(c)[0] for c in srtio.read(path).cues]


BASE = [10.0 + 60 * i for i in range(40)]
SCALE, OFFSET = 25 / 23.976, 16.0
SYNCED = [SCALE * t + OFFSET for t in BASE]


def test_time_parsing_and_formatting():
    assert resync.parse_time("01:02:03,456") == pytest.approx(3723.456)
    assert resync.parse_time("00:00:41.9") == pytest.approx(41.9)
    assert resync.parse_time("12.5") == 12.5
    assert resync.format_time(3723.4564) == "01:02:03,456"
    assert resync.format_time(-1) == "00:00:00,000"


def test_normalize_ignores_sdh_and_speaker_labels():
    assert resync.normalize("MAN: <i>I'm gonna go</i> [door slams]") == resync.normalize("I'm going to go")


def test_reference_fit_recovers_fps_change(tmp_path):
    target, ref = tmp_path / "t.srt", tmp_path / "ref.srt"
    target.write_bytes(make_srt(BASE))
    ref.write_bytes(make_srt(SYNCED))
    assert cli.main(["resync", str(target), "--reference", str(ref)]) == 0
    assert starts_of(tmp_path / "t.resync.srt") == pytest.approx(SYNCED, abs=0.002)
    assert target.read_bytes() == make_srt(BASE)  # original intocado sem --in-place


def test_two_points(tmp_path):
    target = tmp_path / "t.srt"
    target.write_bytes(make_srt(BASE))
    p1 = f"{resync.format_time(BASE[1])}={resync.format_time(SYNCED[1])}"
    p2 = f"{resync.format_time(BASE[-1])}={resync.format_time(SYNCED[-1])}"
    assert resync.main([str(target), "--point", p1, "--point", p2]) == 0
    assert starts_of(tmp_path / "t.resync.srt") == pytest.approx(SYNCED, abs=0.002)


def test_single_point_is_a_shift(tmp_path):
    target = tmp_path / "t.srt"
    target.write_bytes(make_srt(BASE))
    assert resync.main([str(target), "--point", "00:00:10,000=00:00:12,500", "-o", str(tmp_path / "o.srt")]) == 0
    assert starts_of(tmp_path / "o.srt") == pytest.approx([t + 2.5 for t in BASE], abs=0.002)


def test_fps_and_offset(tmp_path):
    target = tmp_path / "t.srt"
    target.write_bytes(make_srt(BASE))
    assert resync.main([str(target), "--fps", "23.976:25", "--offset", "16"]) == 0
    assert starts_of(tmp_path / "t.resync.srt") == pytest.approx(SYNCED, abs=0.002)


def test_apply_to_translation_in_place_keeps_text_encoding_and_backup(tmp_path):
    target, ref, pt = tmp_path / "t.srt", tmp_path / "ref.srt", tmp_path / "t.pt-BR.srt"
    target.write_bytes(make_srt(BASE))
    ref.write_bytes(make_srt(SYNCED))
    original_pt = make_srt(BASE, [f"Fala número {i}, com acentuação." for i in range(40)], eol="\r\n", bom=True)
    pt.write_bytes(original_pt)
    assert resync.main([str(target), "--reference", str(ref), "--apply-to", str(pt), "--in-place"]) == 0
    out = pt.read_bytes()
    assert out.startswith(srtio.UTF8_BOM) and b"\r\n" in out
    assert [c.text for c in srtio.read(pt).cues] == [f"Fala número {i}, com acentuação." for i in range(40)]
    assert starts_of(pt) == pytest.approx(SYNCED, abs=0.002)
    assert (tmp_path / "t.pt-BR.srt.bak").read_bytes() == original_pt


def test_reference_in_other_language_is_rejected(tmp_path, capsys):
    target, ref = tmp_path / "t.srt", tmp_path / "ref.srt"
    target.write_bytes(make_srt(BASE))
    ref.write_bytes(make_srt(SYNCED, [f"Uma frase diferente de número {i} aqui." for i in range(40)]))
    assert resync.main([str(target), "--reference", str(ref)]) == 1
    assert "falas em comum" in capsys.readouterr().err


def test_requires_exactly_one_source(tmp_path):
    target = tmp_path / "t.srt"
    target.write_bytes(make_srt(BASE))
    assert resync.main([str(target)]) == 2
    assert resync.main([str(target), "--offset", "1", "--point", "1=2"]) == 2


def test_dry_run_writes_nothing(tmp_path):
    target = tmp_path / "t.srt"
    target.write_bytes(make_srt(BASE))
    assert resync.main([str(target), "--offset", "1", "--dry-run"]) == 0
    assert not (tmp_path / "t.resync.srt").exists()
