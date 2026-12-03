"""Book parsers: verse segmentation, translation attachment, formulation labels, headings."""
from ingest.book_parsers import catalogue
from ingest.book_parsers.common import Line, YogaMark, segment_verses


def _lines(text, ctx=(0,)):
    return [Line(l, 1, "L", 10, ctx) for l in text.strip().splitlines()]


def test_range_translation_merges_verses_and_labels_formulation():
    text = """
शरमूलेक्षुमूलानि काण्डेक्षुः सेक्षुबालिका॥ २४॥
शतावरी पयंस्या च विदारी कण्टकारिका। जीवन्ती जीवको मेदा वीरा चर्षभको बला।। २५॥
इति बृंहणी गुटिका।
बृंहणी गुटिका--सरपत की जड़, गन्ने की जड़, शतावर,
क्षीरकाकोली, विदारीकन्द, रेंगनी, जीवन्ती, जीवक, मेदा,
इन सबको पानी में पकाये और गोलियाँ बनाकर रख ले॥ २४-२५॥
"""
    marks = []
    verses, _ = segment_verses(_lines(text), yoga_marks=marks)
    assert len(verses) == 1 and (verses[0].start, verses[0].end) == (24, 25)
    assert "क्षीरकाकोली" in verses[0].translation      # list-like Hindi line kept in the paragraph
    assert marks and marks[0].name.startswith("बृंहणी") and marks[0].verse_start == 25


def test_misnumbered_range_goes_to_the_untranslated_verse():
    # the book prints ॥९२-९६॥ although verses 87–92 already have their translation
    text = """
कौटजत्रिफलानिम्बपटोलघननागरैः || ८७॥
पूतिहच्छुक्रमूत्राग्निदोषशोषगरोदरान्। कासासृग्दरपित्तासक्शोथगुल्मगलामयान् | ९२॥
शिलाजतु वटक--इन्द्रजौ, आँवला और सोंठ को लेकर क्वाथ करे॥ ८७-९२॥
पुनर्नवा त्रिवृद्व्योषं विडड्भ दारु चित्रकम्। ९३॥
पुनर्नवामण्डूर---गदहपुर्ना की जड़, सफेद निशोथ, सोंठ को मिलाकर पकायें॥ ९२-९६॥
"""
    verses, _ = segment_verses(_lines(text))
    by_start = {v.start: v for v in verses}
    assert by_start[93].translation.startswith("पुनर्नवामण्डूर")
    assert "पुनर्नवामण्डूर" not in by_start[87].translation


def test_english_translation_and_end_numbers():
    text = """
सघृतां यवागूं पाययेत् । ततः सुरक्तार्षभचर्मप्रच्छदे मृदुनि भूमिशयने शयानाम् ॥१४॥
Then, noticing the fixing of the foetus, thin gruel mixed with ghee should be given to drink. (14)
"""
    verses, _ = segment_verses(_lines(text), translation="english")
    assert verses[0].start == 14 and "thin gruel" in verses[0].translation


def test_label_cleaning_and_kalpana():
    assert catalogue.clean_label("पुनर्नवामण्ड्रमु।") == "पुनर्नवामण्डूरम्"
    assert catalogue.clean_label("नवायसचूर्णम्। र्णम्") == "नवायसचूर्णम्"
    assert catalogue.kalpana_of("नवायसचूर्णम्").startswith("Churna")
    assert catalogue.yoga_id("नवायसचूर्णम्") == catalogue.yoga_id("नवायसचूर्ण")
    assert not catalogue.is_yoga_label("शार्ङ्गधरात्")     # source attribution, not a formulation
    assert not catalogue.is_yoga_label("चूर्णानि")         # group heading


def test_charaka_running_head():
    from ingest.book_parsers import charaka

    idx, pada = charaka._header_label("पाण्डुरोगचिकित्साध्यायः १६ ] चिकित्सास्थानम् ३९९\nबाकी पाठ", None)
    assert charaka.CHAPTERS[idx][3] == 16 and pada == 0
    idx, pada = charaka._header_label("रसायनाध्याय: १|२ ] चिकित्सास्थानम्‌ १९", None)
    assert charaka.CHAPTERS[idx][3] == 1 and pada == 2


def test_yogaratnakar_heading_disease_rules():
    from ingest.book_parsers import yogaratnakara as Y

    forms = Y._forms({**catalogue.DISEASES, **catalogue.EXTRA_DISEASES})
    assert Y.disease_in("रक्तातिसारचिकित्सा", forms) == "atisara"
    assert Y.disease_in("पाण्डुरोगनिदानम्", forms) == "pandu"
    assert Y.disease_in("विषमज्वरः", forms) == "jvara"     # longest name wins over विष


def test_bhela_end_numbers():
    from ingest.book_parsers.bhela import END_NUMBER

    text = "ज्वरघ्नं दीपनीयं च कफपित्तानिलापहम्\nस्रोतसां शोधनं चैव रुचिस्वेदकरं नृणाम् 20"
    verses, _ = segment_verses(_lines(text), translation=None, marker=END_NUMBER)
    assert verses and verses[0].start == 20


def test_sushruta_colophons_and_misbound_pages():
    from ingest.book_parsers import sushruta as S

    m = S.COLOPHON_NUM.search("शालाक्यतन्त्रे वाताभिष्यन्दप्रतिषेधो नाम नवमो5 ध्याय: ।।९।।")
    assert m and m.group(1) == "९"
    t = S.COLOPHON_TITLE.search("शालाक्यतन्त्रे वाताभिष्यन्दप्रतिषेधो नाम नवमो5 ध्याय:")
    assert t and t.group(1).endswith("वाताभिष्यन्दप्रतिषेध")
    assert S._is_opening("अथातो ज्वरप्रतिषेधं व्याख्यास्यामः ॥१॥")
    assert not S._is_opening("अब इसके अनन्तर 'ज्वरप्रतिषेध' अध्याय का व्याख्यान करते हैं")

    def page(pdf, half, num):
        dev = str(num).translate(str.maketrans("0123456789", "०१२३४५६७८९"))
        return (pdf, half, f"उत्तरतन्त्रम् {dev}\nपाठ")
    pages = []
    for pdf in range(100, 130):
        for half, d in (("L", 0), ("R", 1)):
            bp = 2 * pdf + d + 10
            if 110 <= pdf <= 112:
                bp += 240               # a run of leaves bound out of order
            pages.append(page(pdf, half, bp))
    bad = S._misbound_pages(pages)
    assert (111, "L") in bad and (105, "L") not in bad and (115, "R") not in bad


def test_named_formulations_in_text():
    from ingest.book_parsers import formulations as F

    names = {m["name_sa"] or m["name"] for m in F.mentions({
        "sanskrit": "पिप्पल्यादिघृतं पेयं गुल्मिनाम् ॥१७॥ इत्ययं च्यवनप्राशः परमुक्तो रसायनः",
        "hindi": "यह दार्व्यादि घृत है। कल्याणक घृत का सेवन करे। इसका बारीक चूर्ण बनाकर विधिपूर्वक क्वाथ दें।",
        "english": "He should drink Tilvaka ghrta or medicated ghee with the decoction."})}
    assert {"पिप्पल्यादिघृत", "च्यवनप्राश", "दार्व्यादिघृत", "कल्याणकघृत", "Tilvaka ghrta"} <= names
    assert not any("बारीक" in n or "विधिपूर्वक" in n or "medicated" in n.lower() for n in names)
    # one key for one name however it is written
    assert F._merge_key("पिप्पल्यादिघृतम्") == F._merge_key("Pippalyadi ghrita") == F._merge_key("पिप्पल्याद्यं घृतम्")
    rep = F.cluster({"pippalyadighrt": 5, "pippasyadighrt": 1, "tiktakaghrt": 3, "titvakaghrt": 1})
    assert rep["pippasyadighrt"] == "pippalyadighrt" and rep["titvakaghrt"] == "titvakaghrt"
