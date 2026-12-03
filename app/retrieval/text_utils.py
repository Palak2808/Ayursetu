"""Tokenisation shared by the lexical retriever, query understanding and the verifier."""
from __future__ import annotations

from ..translit import phonetic_key, words

STOPWORDS = {
    # English function words
    "a", "an", "the", "of", "in", "on", "for", "to", "and", "or", "is", "are", "was", "were", "be", "by", "with",
    "what", "which", "who", "how", "does", "do", "did", "it", "its", "this", "that", "these", "those", "as", "at",
    "from", "about", "into", "per", "me", "my", "i", "we", "you", "your", "can", "should", "would", "will",
    "there", "their", "them", "they", "also", "any", "all", "some", "such", "has", "have", "had", "not", "no",
    # query boiler-plate common to every question in this domain
    "according", "ayurveda", "ayurvedic", "classical", "classically", "reference", "references", "text", "texts",
    "shloka", "shlokas", "sloka", "verse", "verses", "explain", "tell", "give", "show", "describe", "described",
    "mentioned", "please", "acharya", "acharyas", "samhita", "samhitas", "list", "details", "detail", "used",
    # Hindi function words
    "क्या", "है", "हैं", "के", "की", "का", "में", "से", "को", "और", "लिए", "बताइए", "बताओ", "बताएं", "कैसे",
    "किस", "कौन", "यह", "वह", "पर", "एवं", "तथा", "अनुसार",
}


# Words that describe *what kind* of answer is wanted. They are kept for ranking
# but ignored when judging whether the corpus covers the topic, so that
# "treatment of diabetes" is not considered covered just because some verse
# mentions "treatment".
INTENT_WORDS = {
    "treatment", "treat", "treated", "treating", "therapy", "therapeutic", "management", "manage", "cure", "chikitsa",
    "formulation", "formulations", "yoga", "yogas", "medicine", "medicines", "remedy", "remedies", "drug", "drugs",
    "ingredient", "ingredients", "composition", "preparation", "prepare", "prepared", "method", "dose", "dosage",
    "symptom", "symptoms", "sign", "signs", "cause", "causes", "etiology", "pathogenesis", "disease", "diseases",
    "roga", "principle", "principles", "siddhanta", "compare", "comparison", "difference", "between", "versus",
    "चिकित्सा", "उपचार", "इलाज", "योग", "औषध", "लक्षण", "कारण", "रोग",
}


def coverage_keys(text: str) -> list[str]:
    """Topic words of a query: content words minus intent words."""
    intent = {phonetic_key(w) for w in INTENT_WORDS}
    return [k for k in content_keys(text) if k not in intent]


def content_keys(text: str, min_len: int = 3) -> list[str]:
    """Phonetic keys of the content words in a text (stopwords removed)."""
    out = []
    for w in words(text):
        if w.lower() in STOPWORDS or w.isdigit():
            continue
        k = phonetic_key(w)
        if len(k) >= min_len:
            out.append(k)
    return out


def char_ngrams(key: str, n: int = 3) -> list[str]:
    padded = f"^{key}$"
    if len(padded) <= n:
        return [padded]
    return [padded[i:i + n] for i in range(len(padded) - n + 1)]


def index_tokens(text: str) -> list[str]:
    """Word keys + character trigrams. Trigrams let 'haritaki' find 'harītakīcūrṇayutaiḥ'."""
    toks: list[str] = []
    for k in content_keys(text, min_len=2):
        toks.append("w:" + k)
        toks.extend("g:" + g for g in char_ngrams(k))
    return toks


def key_matches(query_key: str, doc_keys: set[str]) -> bool:
    """A query word is found in a passage if it equals a word or sits inside a compound."""
    if query_key in doc_keys:
        return True
    if len(query_key) >= 4:
        # start of a compound ('haritaki' in 'haritakicurnayutai'); anywhere only for long words
        return any(dk.startswith(query_key) or (len(query_key) >= 8 and query_key in dk)
                   for dk in doc_keys if len(dk) > len(query_key))
    return False


def coverage(query_keys: list[str], doc_keys: set[str]) -> float:
    if not query_keys:
        return 0.0
    return sum(1 for k in query_keys if key_matches(k, doc_keys)) / len(query_keys)
