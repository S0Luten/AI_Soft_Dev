import re

INTIMATE_GUIDANCE = (
    "Translate Russian by meaning, not by adding related actions. "
    "пеггинг or пегинг = pegging, страпон = strap-on, анальная пробка = butt plug, "
    "анальные шарики = anal beads, массажёр простаты = prostate massager, "
    "анальные ласки пальцами = anal fingering, анилингус = anilingus, "
    "кунилингус or куннилингус = cunnilingus, стимуляция клитора = clitoral stimulation, "
    "вульва = vulva, влагалище = vagina, анус = anus, член in sexual context = penis. "
    "Distinguish anal from vaginal penetration. Anatomy or a toy alone does not imply use. "
    "Preserve who acts and who receives. Do not infer gender from anatomy. "
    "Use male masturbation or female masturbation only when specified. "
    "For one adult use solo. На четвереньках alone means all fours, not partner sex. "
)

RUSSIAN_TERMS = {
    "киска": (("pussy", "фиксированный перевод в Studio", "fixed Studio translation"),),
    "гейп": (("gape", "словарная форма заимствования", "dictionary form of this loanword"),),
    "попка": (
        ("butt", "разговорное", "informal"),
        ("bottom", "мягкое или детское слово", "gentle or child-friendly register"),
    ),
    "сиськи": (
        ("boobs", "разговорный сленг", "informal slang"),
        ("breasts", "нейтральное слово", "neutral anatomical term"),
    ),
    "поцелуй взасос": (("French kiss", "разговорное", "informal phrase"),),
    "прелюдия": (
        ("foreplay", "в контексте близости", "intimate context"),
        ("prelude", "в музыке или о вступлении", "music or an introduction"),
    ),
    "заводиться": (
        ("get turned on", "о возбуждении", "about arousal"),
        ("start", "о двигателе", "about an engine"),
        ("get worked up", "о раздражении или волнении", "about agitation"),
    ),
}

ALIASES = {
    "киска": ("киски", "киску", "киской"),
    "гейп": ("гейпа", "гейпом"),
    "попка": ("попки", "попку"),
    "сиськи": ("сисек", "сиськами"),
    "поцелуй взасос": ("поцелуя взасос", "поцелуи взасос"),
    "прелюдия": ("прелюдии", "прелюдию"),
    "заводиться": ("завожусь", "заводится"),
}

RUSSIAN_SLANG_GUIDANCE = (
    "Always translate «киска» and its inflections as pussy. Use these other English equivalents according to context: "
    + "; ".join(
        f"«{source}» → {target} ({english_context})"
        for source, senses in RUSSIAN_TERMS.items()
        for target, _, english_context in senses
    )
    + ". If the Russian term is ambiguous, distinguish its senses."
)


def translate_fixed_terms(text: str) -> str:
    return re.sub(r"\bкиск(?:а|и|у|е|ой|ою|ам|ами|ах)\b", "pussy", text, flags=re.I)


def fixed_dictionary_answer(text: str) -> str | None:
    if not re.match(
        r"\s*(?:переведи(?:те)?|как перевести|как по-английски|translate)\b", text, re.I
    ):
        return None
    requested = re.findall(r'[«"]([^»"]+)[»"]', text)
    if not requested:
        single = re.fullmatch(
            r"\s*(?:переведи(?:те)?(?: на английский)?|как перевести|как по-английски|translate)"
            r"\s+([а-яё]+)[?.!]?\s*",
            text,
            re.I,
        )
        requested = [single[1]] if single else []
    translations = {
        form: senses[0][0]
        for word, senses in RUSSIAN_TERMS.items()
        if len(senses) == 1
        for form in (word, *ALIASES.get(word, ()))
    }
    words = [word.strip().casefold() for word in requested]
    if any(translate_fixed_terms(word) == "pussy" for word in words) and all(
        word in translations for word in words
    ):
        return ", ".join(translations[word] for word in words)
    return None


def glossary(text: str = "") -> str:
    """Format the verified entries matching words in a Russian question."""
    words = " " + " ".join(re.findall(r"[а-яё]+", text.casefold())) + " "
    lines = [
        f"«{source}» → {target} — {russian_context}"
        for source, senses in RUSSIAN_TERMS.items()
        if not text.strip()
        or any(f" {form} " in words for form in (source, *ALIASES.get(source, ())))
        for target, russian_context, _ in senses
    ]
    return "\n".join(lines)
