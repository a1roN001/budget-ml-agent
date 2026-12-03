from __future__ import annotations

import re
from typing import Any, Dict, List
from pydantic import BaseModel, ConfigDict, Field
import simplemma

from agent.tools.base import Tool


class NLPPreprocessInput(BaseModel):
    """Схема входных аргументов для инструмента nlp_preprocess."""
    model_config = ConfigDict(extra="forbid")

    text: str = Field(
        ...,
        description="Input text in Russian, English, or mixed language to normalize, tokenize, and lemmatize.",
    )


def _detect_token_lang(token: str) -> str:
    """Определяет язык отдельного токена по алфавиту."""
    has_cyrillic = bool(re.search(r"[а-яё]", token))
    has_latin = bool(re.search(r"[a-z]", token))

    if has_cyrillic and not has_latin:
        return "ru"
    if has_latin and not has_cyrillic:
        return "en"
    return "unknown"


def nlp_preprocess(text: str) -> Dict[str, Any]:
    """
    Выполняет предобработку текста:
    - нижний регистр
    - удаление пунктуации и нормализация пробелов
    - токенизация
    - лемматизация (RU / EN / смешанный текст)
    - определение языка
    """
    if not text or not text.strip():
        return {
            "original_text": text,
            "normalized_text": "",
            "tokens": [],
            "lemmas": [],
            "language_detected": "unknown",
        }

    # 1. Lowercasing и удаление пунктуации (оставляем буквы, цифры и пробелы)
    lowered = text.lower()
    cleaned = re.sub(r"[^\w\s]", " ", lowered, flags=re.UNICODE)
    cleaned = cleaned.replace("_", " ")

    # 2. Нормализация пробелов и токенизация
    tokens: List[str] = cleaned.split()
    normalized_text = " ".join(tokens)

    if not tokens:
        return {
            "original_text": text,
            "normalized_text": "",
            "tokens": [],
            "lemmas": [],
            "language_detected": "unknown",
        }

    # 3. Пословная лемматизация и подсчет языков
    lemmas: List[str] = []
    lang_counts = {"ru": 0, "en": 0}

    for token in tokens:
        lang = _detect_token_lang(token)
        if lang in ("ru", "en"):
            lang_counts[lang] += 1
            lemma = simplemma.lemmatize(token, lang=lang)
        else:
            # Числа или смешанные токены оставляем как есть
            lemma = token
        lemmas.append(lemma)

    # 4. Определение общего языка текста
    if lang_counts["ru"] > 0 and lang_counts["en"] > 0:
        detected_lang = "mixed"
    elif lang_counts["ru"] > 0:
        detected_lang = "ru"
    elif lang_counts["en"] > 0:
        detected_lang = "en"
    else:
        detected_lang = "unknown"

    return {
        "original_text": text,
        "normalized_text": normalized_text,
        "tokens": tokens,
        "lemmas": lemmas,
        "language_detected": detected_lang,
    }


nlp_preprocess_tool = Tool(
    name="nlp_preprocess",
    description=(
        "Normalize, tokenize, and lemmatize Russian or English text. "
        "Returns normalized text, tokens, lemmas, and detected language."
    ),
    input_schema=NLPPreprocessInput,
    func=nlp_preprocess,
)
