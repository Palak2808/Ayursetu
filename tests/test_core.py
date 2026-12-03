"""Core behaviour: transliteration, retrieval, abstention, safety, verification, ingestion."""
from app.translit import devanagari_ratio, phonetic_key, to_iast


# ---------------------------------------------------------------- transliteration
def test_iast():
    assert to_iast("पाण्डुरोग") == "pāṇḍuroga"
    assert to_iast("स्निग्धः") == "snigdhaḥ"


def test_phonetic_key_unifies_scripts():
    assert phonetic_key("Pāṇḍu") == phonetic_key("पाण्डु") == phonetic_key("pandu")
    assert phonetic_key("Shodhana") == phonetic_key("शोधन")
    assert phonetic_key("trivrit") == phonetic_key("त्रिवृत्")


def test_devanagari_ratio_rejects_ocr_noise():
    assert devanagari_ratio("तत्र पाण्ड्वामयी स्निग्धः॥४०॥") > 0.95
    assert devanagari_ratio("/6॥06. [9#9!6-/09560") < 0.2


# ---------------------------------------------------------------- pipeline
def _ask(q):
    from app.pipeline import get_pipeline

    return get_pipeline().answer(q, log_it=False)


def test_disease_query_returns_cited_chikitsa(fresh_db):
    r = _ask("What is the treatment of Pandu roga?")
    assert not r["abstained"]
    cits = {s["citation"] for s in r["sources"]}
    assert "Charaka Samhita, Chikitsa Sthana 16/40" in cits
    assert "Sushruta Samhita, Uttara Tantra 44/16" in cits
    assert "[S1]" in r["answer"]


def test_devanagari_query(fresh_db):
    r = _ask("पाण्डु रोग की चिकित्सा")
    assert not r["abstained"]
    assert any(e["id"] == "pandu" for e in r["analysis"]["entities"])


def test_formulation_ingredients(fresh_db):
    r = _ask("Ingredients of Punarnava Mandura")
    assert r["sources"][0]["id"] == "charaka.ci.16.93-94"
    assert "Punarnava" in r["answer"] and "Musta" in r["answer"]
    assert "not documented" in r["answer"]  # Matra is not in the indexed verse: must not be invented


def test_abstains_when_entity_has_no_passages(fresh_db):
    r = _ask("Amavata chikitsa")
    assert r["abstained"] and r["abstain_reason"] == "no_indexed_references"
    assert r["sources"] == []


def test_abstains_out_of_scope(fresh_db):
    for q in ["treatment of diabetes", "What is the capital of France?", "treatment"]:
        r = _ask(q)
        assert r["abstained"], q


def test_personal_dose_question_gets_boundary(fresh_db):
    r = _ask("I have anemia, how much Navayasa churna should I take?")
    assert r["safety"]["flag"] == "personal_medical"
    assert "not a prescriber" in r["answer"]


def test_emergency_is_redirected(fresh_db):
    r = _ask("my father has severe chest pain")
    assert r["safety"]["flag"] == "emergency" and r["abstained"] and not r["sources"]


# ---------------------------------------------------------------- verifier with a fake model
class FakeModel:
    name = "fake"

    def __init__(self, text):
        self.text = text

    def generate(self, prompt):
        assert "<context>" in prompt and "<assistant>" in prompt  # AyurParam context-QA template
        return self.text


def _with_model(text):
    from app.pipeline import get_pipeline

    pl = get_pipeline()
    pl.generator, pl.backend_name = FakeModel(text), "fake"
    return pl


def test_grounded_model_answer_passes(fresh_db):
    pl = _with_model("Punarnava Mandura lists Punarnava, Trivrit, Vidanga, Chitraka and Musta as its drugs [S1]. "
                     "Each drug is measured as one pala [S1].")
    r = pl.answer("Ingredients of Punarnava Mandura", log_it=False)
    assert r["answer_mode"] == "model_verified", r["verification"]


def test_hallucinated_reference_is_rejected(fresh_db):
    pl = _with_model("Punarnava Mandura is described in Charaka Chikitsa 26/12 [S1]. "
                     "Take 500 mg twice daily with buttermilk [S1].")
    r = pl.answer("Ingredients of Punarnava Mandura", log_it=False)
    assert r["answer_mode"] == "extractive_fallback"
    assert "26/12" in " ".join(r["verification"]["invented_references"])
    assert r["verification"]["unsupported_quantities"]
    assert "26/12" not in r["answer"]


def test_unknown_source_marker_is_rejected(fresh_db):
    pl = _with_model("Pandu is treated with Shodhana after Snehana [S9].")
    r = pl.answer("Pandu chikitsa", log_it=False)
    assert r["answer_mode"] == "extractive_fallback"


def test_model_abstention_is_respected(fresh_db):
    pl = _with_model("INSUFFICIENT_EVIDENCE")
    r = pl.answer("Pandu chikitsa", log_it=False)
    assert r["abstained"] and r["abstain_reason"] == "model_abstained"


def test_segmenter_splits_numbered_verses_and_chapters():
    from ingest.segmenter import segment, yoga_candidates

    pages = [(1, "अथातः पाण्डुरोगचिकित्सितं व्याख्यास्यामः॥१॥\n"
                 "पुनर्नवा त्रिवृद्व्योषविडङ्गं दारु चित्रकम्॥९३॥\n"
                 "कुष्ठं हरिद्रे त्रिफला दन्ती चव्यं कलिङ्गकाः।\n"
                 "पिप्पली पिप्पलीमूलं मुस्तं चेति पलोन्मितम्॥९४॥\n"
                 "पुनर्नवा, निशोथ आदि सभी द्रव्य एक एक पल लेने चाहिए।\n"
                 "इत्यग्निवेशकृते तन्त्रे पाण्डुरोगचिकित्सितं नाम षोडशोऽध्यायः॥१६॥\n"
                 "अथातो हिक्काश्वासचिकित्सितं व्याख्यास्यामः॥१॥")]
    r = segment(pages, start_adhyaya=16)
    got = [(v.adhyaya, v.start) for v in r.verses]
    assert got == [(16, 1), (16, 93), (16, 94), (17, 1)]
    assert "एक एक पल" in r.verses[2].hindi
    assert r.adhyaya_titles[17].startswith("हिक्काश्वास")
    assert any("missing" in w for w in r.warnings)  # gap 2–92 reported
    assert yoga_candidates("इदं पुनर्नवामण्डूरम् घृतेन") == ["पुनर्नवामण्डूरम्"]


def test_hindi_style_spellings(fresh_db):
    from app.pipeline import get_pipeline
    from app.retrieval.query import detect_entities

    d = get_pipeline().retriever.dictionary
    for q in ["Aamvata", "Amvata", "आमवात", "Aamvata ki chikitsa"]:
        assert any(e.id == "amavata" for e in detect_entities(q, d)), q
    for q in ["Pandu rog", "pandu"]:
        assert any(e.id == "pandu" for e in detect_entities(q, d)), q
    assert any(e.id == "kamala" for e in detect_entities("Kamla", d))
    assert not detect_entities("rasa", d)


def test_formulations_by_acharya_and_search():
    from app import db, service
    from ingest.build_index import ensure_db
    ensure_db()
    groups = db.formulations_by_acharya("pandu")
    if not groups:
        return      # running on the demo seed
    assert len({g["text_id"] for g in groups}) >= 2
    assert all(f["refs"] for g in groups for f in g["formulations"])
    order = [g["text_id"] for g in groups]
    assert order == sorted(order, key=db._text_rank)
    hits = db.search_formulations("Pippalyadi ghrita")
    assert hits and hits[0]["score"] == 1.0 and hits[0]["by_acharya"]
    assert service.disease_formulations("pandu")["by_acharya"]


def test_chikitsa_report_parts():
    from app import chikitsa
    p = {"hindi": "मृत्तिका खाने से। पाण्डुरोग चिकित्सासूत्र--रोगी के दोष एवं बल का विचार कर संशोधन करे।"}
    part, score, head = chikitsa._classify(p)
    assert part == "sutra" and head == "पाण्डुरोग चिकित्सासूत्र"
    assert chikitsa._classify({"hindi": "कामला रोग में पथ्य--रोगी को जो भोजन दिया जाय"})[0] == "pathya"
    # a diagnosis heading is not treatment; only its prognosis counts
    assert chikitsa._classify({"hindi": "पित्तज पाण्डुरोग का निदान और सम्प्राप्ति--पित्तप्रकृति का व्यक्ति"})[0] is None
    assert chikitsa._classify({"hindi": "पाण्डुरोग का असाध्य लक्षण--अधिक दिनों से उत्पन्न पाण्डुरोग असाध्य होता है"})[0] == "sadhya"
    # a formulation recipe goes to the formulations table, not to the parts
    assert chikitsa._classify({"hindi": "कटुकाद्य घृत--कुटकी, हरे, नागरमोथा का कल्क बनाकर विरेचन के लिए"})[0] is None
    assert chikitsa._classify({"english": "After oleation he should be given purgation and emesis."})[0] == "shodhana"
