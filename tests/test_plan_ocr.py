import plan_ocr


def w(t, x, y, wd=40, h=12):
    return {"t": t, "x": x, "y": y, "w": wd, "h": h}


def test_labels_take_size_below_them():
    words = [w("BEDROOM", 100, 100, 70), w("11'0\"", 95, 116), w("X", 138, 116, 8), w("13'0\"", 150, 116),
             w("M.BED", 400, 100, 50), w("12'0\"X15'0\"", 395, 116, 80),
             w("TOILET", 250, 100, 50), w("5'0\"X8'0\"", 245, 116, 70),
             w("LIVING", 100, 300, 50), w("13'0\"X20'0\"", 95, 316, 80)]
    beds = plan_ocr.pair_bedrooms(plan_ocr.lines_from_words(words))
    assert sorted(beds) == [[11.0, 13.0], [12.0, 15.0]]


def test_tsv_parsing():
    tsv = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n" \
          "5\t1\t1\t1\t1\t1\t10\t20\t30\t12\t91\tBEDROOM\n5\t1\t1\t1\t1\t2\t0\t0\t0\t0\t-1\t\n"
    assert plan_ocr.words_from_tsv(tsv) == [{"t": "BEDROOM", "x": 10, "y": 20, "w": 30, "h": 12}]
