from srt_translate.layout import rewrap

LONG = "Achei que você tinha dito que esse cara ganhou dinheiro com liquidificadores?"


def test_short_text_untouched():
    assert rewrap("Cadê a Jane?", 42) == "Cadê a Jane?"
    assert rewrap("Linha um\nlinha dois", 42) == "Linha um\nlinha dois"


def test_long_line_is_balanced_in_two():
    out = rewrap(LONG, 42)
    top, bottom = out.split("\n")
    assert f"{top} {bottom}" == LONG
    assert (len(top), len(bottom)) == (39, 37)  # divisão mais equilibrada possível


def test_tie_prefers_shorter_top_line():
    assert rewrap("aaaa bbbb cccc dddd eeee", 12) == "aaaa bbbb\ncccc dddd eeee"


def test_unbalanced_two_lines_are_rebalanced():
    out = rewrap("Achei que você tinha dito que esse cara ganhou\ndinheiro com isso?", 42)
    assert all(len(ln) <= 42 for ln in out.split("\n")) and out.count("\n") == 1


def test_tags_are_kept_and_not_split():
    text = '<font color="#ffff00">' + LONG + "</font>"
    out = rewrap(text, 42)
    assert out.replace("\n", " ") == text
    assert out.startswith('<font color="#ffff00">')  # não quebrou dentro da tag
    assert all(len(ln) <= 42 + len('<font color="#ffff00">') for ln in out.split("\n"))


def test_tags_do_not_count_toward_width():
    assert rewrap("<i>" + "a" * 40 + "</i>", 42) == "<i>" + "a" * 40 + "</i>"


def test_dialogue_is_left_alone():
    text = "- " + LONG + "\n- Sim."
    assert rewrap(text, 42) == text


def test_no_spaces_is_left_alone():
    assert rewrap("x" * 60, 42) == "x" * 60


def test_disabled():
    assert rewrap(LONG, 0) == LONG
