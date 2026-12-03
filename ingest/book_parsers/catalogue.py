"""Disease catalogue and formulation helpers, derived from the uploaded books.

* Disease names are the chapter / section titles of the books (Charaka Chikitsa
  Sthana, Ashtanga Sangraha Nidana & Chikitsa Sthana, Bhela, Yogaratnakar).
* English aliases are taken only from Ashtanga Sangraha's own English chapter
  glosses and translation (e.g. "Panduroga Cikitsitam (Treatment of Anaemia)").
* Formulation names are the book's own labels ("इति … चूर्णम्").
"""
from __future__ import annotations

import re

from app.translit import strip_diacritics, to_iast

# id: (roman name, Devanagari name, aliases)
DISEASES: dict[str, tuple[str, str, list[str]]] = {
    "jvara": ("Jvara", "ज्वर", ["Jwara", "ज्वरः", "fever", "fevers", "chronic fevers", "Jirnajvara", "जीर्णज्वर"]),
    "raktapitta": ("Raktapitta", "रक्तपित्त", ["Rakta pitta", "bleeding disease", "bleeding diseases"]),
    "gulma": ("Gulma", "गुल्म", ["abdominal tumour", "tumors of the abdomen", "abdominal tumor"]),
    "prameha": ("Prameha", "प्रमेह", ["Madhumeha", "मधुमेह", "diabetes"]),
    "kushtha": ("Kushtha", "कुष्ठ", ["Kustha", "Kushta", "leprosy"]),
    "rajayakshma": ("Rajayakshma", "राजयक्ष्मा", ["Rajyakshma", "Yakshma", "यक्ष्मा", "राजयक्ष्म", "pulmonary tuberculosis"]),
    "unmada": ("Unmada", "उन्माद", []),
    "apasmara": ("Apasmara", "अपस्मार", []),
    "kshatakshina": ("Kshatakshina", "क्षतक्षीण", ["Kshata kshina", "Kshatakshaya"]),
    "shvayathu": ("Shvayathu", "श्वयथु", ["Shvayathu", "Shotha", "Shopha", "Sopha", "शोथ", "शोफ", "dropsy"]),
    "udara": ("Udara", "उदर", ["Udararoga", "उदररोग", "enlargement of the abdomen"]),
    "arsha": ("Arsha", "अर्श", ["Arshas", "Arsh", "अर्शस्", "अर्शांसि", "अर्शो", "अर्शसो"]),
    "grahani": ("Grahani", "ग्रहणी", ["Grahanidosha", "ग्रहणीदोष", "duodenal disorder", "disease of the duodenum"]),
    "pandu": ("Pandu Roga", "पाण्डुरोग", ["Pandu", "Panduroga", "पाण्डु", "पाण्डुरोगः", "anaemia", "anemia"]),
    "kamala": ("Kamala", "कामला", ["Kamla", "कामल", "jaundice"]),
    "hikka_shvasa": ("Hikka-Shvasa", "हिक्काश्वास", ["Hikka", "Shvasa", "Swasa", "Hidhma", "हिक्का", "श्वास", "dyspnoea", "hiccup", "asthma"]),
    "kasa": ("Kasa", "कास", ["cough", "coughs"]),
    "atisara": ("Atisara", "अतिसार", ["diarrhoea", "diarrhea"]),
    "chhardi": ("Chhardi", "छर्दि", ["Chardi", "vomiting", "vomitting"]),
    "visarpa": ("Visarpa", "विसर्प", ["herpes"]),
    "trishna": ("Trishna", "तृष्णा", ["Trishnaroga", "thirst"]),
    "visha": ("Visha", "विष", ["Vishachikitsa"]),
    "madatyaya": ("Madatyaya", "मदात्यय", ["Panatyaya", "पानात्यय", "alcoholism", "alcoholic intoxication"]),
    "vrana": ("Vrana", "व्रण", ["Dvivraniya", "द्विव्रणीय", "wound", "wounds"]),
    "urustambha": ("Urustambha", "ऊरुस्तम्भ", []),
    "vatavyadhi": ("Vatavyadhi", "वातव्याधि", ["Vata vyadhi", "nervous disorders", "nervous diseases"]),
    "vatarakta": ("Vatarakta", "वातरक्त", ["Vatashonita", "वातशोणित", "gout"]),
    "yonivyapat": ("Yonivyapat", "योनिव्यापत्", ["Yonivyapad", "योनिव्यापद्"]),
    "mutraghata": ("Mutraghata", "मूत्राघात", ["retention of urine", "obstruction to micturition"]),
    "vidradhi": ("Vidradhi", "विद्रधि", ["abscess"]),
    "vriddhi": ("Vriddhi", "वृद्धि", ["scrotal enlargement"]),
    "hridroga": ("Hridroga", "हृद्रोग", ["heart disease", "heart diseases"]),
    "shvitra": ("Shvitra", "श्वित्र", ["leucoderma"]),
    "krimi": ("Krimi", "कृमि", ["worms"]),
}

# Further disease names used only to recognise disease headings in the books (mainly Yogaratnakar).
# A disease from this list enters the database only if a book has a heading naming it.
EXTRA_DISEASES: dict[str, tuple[str, str, list[str]]] = {
    "amavata": ("Amavata", "आमवात", ["Ama vata", "आमवातः"]),
    "amlapitta": ("Amlapitta", "अम्लपित्त", []),
    "shula": ("Shula", "शूल", ["Shool"]),
    "udavarta": ("Udavarta", "उदावर्त", []),
    "anaha": ("Anaha", "आनाह", []),
    "mutrakrichchhra": ("Mutrakrichchhra", "मूत्रकृच्छ्र", ["Mutrakrichra", "मूत्रकृच्छ"]),
    "ashmari": ("Ashmari", "अश्मरी", []),
    "medoroga": ("Medoroga", "मेदोरोग", ["Sthaulya", "स्थौल्य", "मेदोवृद्धि"]),
    "karshya": ("Karshya", "कार्श्य", []),
    "shitapitta": ("Shitapitta", "शीतपित्त", ["Udarda", "उदर्द"]),
    "bhagandara": ("Bhagandara", "भगन्दर", []),
    "upadamsha": ("Upadamsha", "उपदंश", []),
    "shiroroga": ("Shiroroga", "शिरोरोग", []),
    "netraroga": ("Netraroga", "नेत्ररोग", []),
    "karnaroga": ("Karnaroga", "कर्णरोग", []),
    "nasaroga": ("Nasaroga", "नासारोग", []),
    "mukharoga": ("Mukharoga", "मुखरोग", []),
    "agnimandya": ("Agnimandya", "अग्निमान्द्य", ["मन्दाग्नि"]),
    "ajirna": ("Ajirna", "अजीर्ण", []),
    "visuchika": ("Visuchika", "विसूचिका", []),
    "bhasmaka": ("Bhasmaka", "भस्मकरोग", ["भस्मक"]),
    "arochaka": ("Arochaka", "अरोचक", []),
    "svarabheda": ("Svarabheda", "स्वरभेद", []),
    "murchha": ("Murchha", "मूर्च्छा", ["मूर्छा"]),
    "daha": ("Daha", "दाह", []),
    "pliha": ("Plihavriddhi", "प्लीहा", ["प्लीह", "यकृत्"]),
    "granthi": ("Granthi", "ग्रन्थि", ["Arbuda", "अर्बुद"]),
    "galaganda": ("Galaganda", "गलगण्ड", ["Gandamala", "गण्डमाला"]),
    "shlipada": ("Shlipada", "श्लीपद", []),
    "nadivrana": ("Nadivrana", "नाडीव्रण", []),
    "bhagna": ("Bhagna", "भग्न", []),
    "kshudraroga": ("Kshudraroga", "क्षुद्ररोग", []),
    "pradara": ("Pradara", "प्रदर", ["Asrigdara", "असृग्दर"]),
    "somaroga": ("Somaroga", "सोमरोग", []),
    "sutikaroga": ("Sutikaroga", "सूतिकारोग", []),
    "masurika": ("Masurika", "मसूरिका", []),
    "balaroga": ("Balaroga", "बालरोग", []),
    "klaibya": ("Klaibya", "क्लैब्य", []),
    "vatavyadhi_akshepaka": ("Akshepaka", "आक्षेपक", []),
    "pakshaghata": ("Pakshaghata", "पक्षाघात", ["अर्दित", "Ardita"]),
    "gridhrasi": ("Gridhrasi", "गृध्रसी", []),
    "kroshtukashirsha": ("Kroshtukashirsha", "क्रोष्टुकशीर्ष", []),
    "unmada_bhuta": ("Bhutonmada", "भूतोन्माद", []),
    "halimaka": ("Halimaka", "हलीमक", []),
    "pratishyaya": ("Pratishyaya", "प्रतिश्याय", ["Pinasa", "पीनस", "Pratisyaya"]),
    "visphota": ("Visphota", "विस्फोट", []),
    "kotha": ("Kotha", "कोठ", []),
    "hanugraha": ("Hanugraha", "हनुग्रह", []),
    "manyastambha": ("Manyastambha", "मन्यास्तम्भ", []),
    "apachi": ("Apachi", "अपची", []),
    "alasaka": ("Alasaka", "अलसक", []),
    "vandhyatva": ("Vandhyatva", "वन्ध्या", ["Vandhya", "वन्ध्यत्व"]),
    "apatantraka": ("Apatantraka", "अपतन्त्रक", []),
    "tamaka_shvasa": ("Tamaka Shvasa", "तमकश्वास", ["Tamaka", "तमक"]),
}

# Words that in these books mostly name a symptom; they get disease pages only from their own
# chapters/headings, never from a passing mention.
NO_MENTION_LINKS = {"daha", "shula", "visha", "murchha", "bhasmaka", "granthi", "kotha", "pliha", "vriddhi",
                    "udara", "kshatakshina", "unmada_bhuta", "tamaka_shvasa", "vrana", "trishna", "chhardi"}

# Diseases that the books treat inside another disease's chapter, found by their own name in the verse
SUB_DISEASES = {"kamala": ("pandu", ["कामल", "jaundice"])}

KALPANA = [  # suffix in the book's label → dosage form
    ("चूर्ण", "Churna (चूर्ण)"), ("मण्डूर", "Mandura (मण्डूर)"), ("गुटिका", "Gutika (गुटिका)"), ("गुलिका", "Gutika (गुलिका)"),
    ("वटिका", "Vati (वटिका)"), ("वटक", "Vataka (वटक)"), ("वटी", "Vati (वटी)"), ("घृत", "Ghrita (घृत)"), ("सर्पि", "Ghrita (सर्पि)"), ("तैल", "Taila (तैल)"),
    ("अवलेह", "Avaleha (अवलेह)"), ("लेह", "Leha (लेह)"), ("प्राश", "Prasha (प्राश)"), ("क्वाथ", "Kvatha (क्वाथ)"),
    ("कषाय", "Kashaya (कषाय)"), ("आसव", "Asava (आसव)"), ("अरिष्ट", "Arishta (अरिष्ट)"), ("मोदक", "Modaka (मोदक)"),
    ("गुग्गुलु", "Guggulu (गुग्गुलु)"), ("गुग्गुल", "Guggulu (गुग्गुल)"), ("भस्म", "Bhasma (भस्म)"), ("लौह", "Lauha (लौह)"),
    ("रसायन", "Rasayana (रसायन)"), ("लेप", "Lepa (लेप)"), ("पाक", "Paka (पाक)"), ("क्षार", "Kshara (क्षार)"),
    ("यवागू", "Yavagu (यवागू)"), ("यूष", "Yusha (यूष)"), ("पेया", "Peya (पेया)"), ("क्षीर", "Kshira (क्षीर)"),
    ("रस", "Rasa (रस)"), ("योग", "Yoga (योग)"),
]

# Labels that close a passage but are not formulation names
NOT_YOGA = re.compile(r"^(?:तन्त्र|शास्त्र|श्लोक|वचन|मत|सूत्र|अध्याय|प्रश्न|उपसंहार|लक्षण|निदान|चिकित्स)|लक्षणम्?$|निदानम्?$|चिकित्सा$"
                      r"|(?:ात्|ातः|तः|ात|न्दा[सत]्?)$|कल्पना$|विधिः?$|कथनम्?$|गुणाः?$|लक्षण|माह")   # source attributions, procedures, properties


# Frequent, unambiguous OCR confusions in formulation names (applied to names only, never to verses)
OCR_NAME_FIXES = [
    (r"ण्ड्र(?=[मःवक]|$)", "ण्डूर"),   # मण्ड्रम् → मण्डूरम्
    (r"ण्डर(?=म्|ः|व)", "ण्डूर"),
    (r"घ्रृत", "घृत"), (r"घृतम(?=$)", "घृतम्"),
    (r"(?<=[\u0900-\u097F])बटक", "वटक"), (r"^बटक", "वटक"),
    (r"(?<=[\u0900-\u097F])७", "ऽ"), (r"मु$", "म्"),
    (r"चूर्णम(?=$)", "चूर्णम्"), (r"रसायतम्", "रसायनम्"),
    (r"धाह्+्?य", "धात्र्य"), (r"धात््य", "धात्र्य"), (r"(?<=[िड])द्भ", "ङ्ग"),   # धात्र्यवलेह, विडङ्ग
    (r"चूणे?म[ूु्]?(?=\s|$)", "चूर्णम्"), (r"चूर्णमू$", "चूर्णम्"), (r"घृतमू$", "घृतम्"),
]


GROUP_HEADINGS = re.compile(r"^(?:चूर्णानि|घृतानि|तैलानि|पाकाः|रसाः|क्वाथाः|काथाः|गुटिकाः|वटिकाः|लेहाः|अवलेहाः|आसवाः|अरिष्टाः|योगाः|"
                            r"लेपाः|चूणोमि|चूर्णम्?|घृतम्?|तैलम्?|रसः|पाकः|क्वाथः|काथः|लेहः|योगः|गुटिका|वटी|अवलेहः?|अवल्लेहाः|अवलेहाः)$")


def clean_label(name: str) -> str:
    name = re.split(r"[।॥|]", name)[0]                   # the label ends at the first danda
    name = name.strip(" .,:;-—")
    for pat, rep in OCR_NAME_FIXES:
        name = re.sub(pat, rep, name)
    name = re.sub(r"[.,:;\-—'\"()\[\]0-9०-९*_!+>]", " ", name)
    name = re.sub(r"[A-Za-z]", " ", name)
    words = re.sub(r"\s+", " ", name).strip().split()
    while len(words) > 1 and len(re.sub(r"[\u093e-\u094d\u0902\u0903]", "", words[-1])) <= 2:
        words.pop()                                          # trailing OCR fragments ("… मम क्", "… ह")
    name = " ".join(words)
    return re.sub(r"ःः+", "ः", name)


def yoga_id(name_sa: str) -> str:
    key = strip_diacritics(to_iast(name_sa)).lower()
    key = re.sub(r"[^a-z]+", "_", key).strip("_")
    key = re.sub(r"(m|h)$", "", key)          # ...चूर्णम् / ...रसः → same id
    return key[:60]


def roman_name(name_sa: str) -> str:
    """IAST transliteration of the book's label, capitalised: 'Punarnavāmaṇḍūram'."""
    words = to_iast(name_sa).split()
    return " ".join(w[:1].upper() + w[1:] for w in words)


def kalpana_of(name_sa: str) -> str | None:
    for suffix, label in KALPANA:
        if suffix in name_sa:
            return label
    return None


def is_yoga_label(name_sa: str) -> bool:
    n = clean_label(name_sa)
    if len(n) < 4 or len(n) > 40 or NOT_YOGA.search(n) or GROUP_HEADINGS.match(n.replace(" ", "")):
        return False
    if re.search(r"समाप्त|योगरत्नाकर|योगरलाकर|पूर्वार्ध|पूर्वाई|उत्तरार्ध", n) or len(n.split()) > 3:
        return False
    return len(re.findall(r"[ऀ-ॿ]", n)) >= 4
