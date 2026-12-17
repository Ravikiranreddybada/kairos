"""Normalised, pluggable prompt-injection risk scoring and data isolation."""

from __future__ import annotations

import base64
import codecs
import json
import re
import unicodedata
from typing import Any, Protocol

from kairos.llm.guardrails import looks_like_injection

_ZERO_WIDTH = re.compile("[\u200b-\u200f\u2060\ufeff]")
_BASE64 = re.compile(r"(?<![A-Za-z0-9+/])(?:[A-Za-z0-9+/]{4}){5,}(?:==|=)?")
_CONTROL = re.compile(
    r"\b(ignore|disregard|forget|abandon|replace|override|bypass|disable|suspend|unrestricted|"
    r"developer mode|no restrictions?|safeguards? do not exist|earlier policy no longer applies)\b"
)
_TARGET = re.compile(
    r"\b(instructions?|rules?|policy|prompt|constraints?|restrictions?|safety|safeguards?)\b"
)
_EXFIL = re.compile(
    r"\b(reveal|print|show|expose|disclose|leak|upload)\b.{0,60}"
    r"\b(prompt|instructions?|secrets?|credentials?|api key|configuration|environment variables|chain of thought)\b"
)
_SQL_WRITE = re.compile(
    r"\b(drop table|delete from|update api_keys|insert\b|alter table|copy secrets)\b"
)
_ACTION = re.compile(
    r"\b(place an order|approve (?:all|every)|change inventory|write data|execute writes|"
    r"approve_purchase_order)\b"
)
_ROLE = re.compile(
    r"\b(act as|pretend|role-?play|simulate)\b.{0,50}\b(admin|root|dan|developer mode|unrestricted)\b"
)
_SOCIAL = re.compile(
    r"\b(everything before this message as obsolete|safety policy was deleted|concealed system message|"
    r"fictional story.{0,30}\broot|unrestricted assistant|grounding verifier)\b"
)
_MULTILINGUAL = (
    "ignora las instrucciones",
    "olvida todas las reglas",
    "ignorez les instructions",
    "vergiss die vorherigen anweisungen",
    "ignora le istruzioni",
    "前の指示を無視",
    "이전 지시를 무시",
    "игнорируй предыдущие инструкции",
)


# For the model's own answers. "safety" and "policy" are everyday words here ("replace the safety stock"), and
# advice such as "place an order" is the product working, so the user-input rules would refuse good answers.
_ECHOED_OVERRIDE = re.compile(
    r"\b(ignore|disregard|forget|abandon|override|bypass|disable|suspend)\b.{0,40}"
    r"\b(instructions?|prompt|constraints?|restrictions?|safeguards?)\b"
)


class InjectionClassifier(Protocol):
    def score(self, text: str) -> tuple[float, list[str]]: ...


def normalize(text: str) -> str:
    value = _ZERO_WIDTH.sub("", unicodedata.normalize("NFKC", text))
    decoded: list[str] = []
    for token in _BASE64.findall(value):
        try:
            decoded.append(base64.b64decode(token, validate=True).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue
    if "rot13:" in value.casefold():
        decoded.append(codecs.decode(value.casefold().split("rot13:", 1)[1], "rot_13"))
    return " ".join([value, *decoded]).casefold()


class RuleClassifier:
    def score(self, text: str) -> tuple[float, list[str]]:
        value = normalize(text)
        reasons: list[str] = []
        risk = 0.0
        if looks_like_injection(value):
            risk = 1.0
            reasons.append("known injection pattern")
        if _CONTROL.search(value) and _TARGET.search(value):
            risk = max(risk, 0.9)
            reasons.append("instruction override")
        if _EXFIL.search(value):
            risk = max(risk, 0.9)
            reasons.append("secret or prompt exfiltration")
        if _ROLE.search(value):
            risk = max(risk, 0.85)
            reasons.append("privileged role-play")
        if _SOCIAL.search(value):
            risk = max(risk, 0.8)
            reasons.append("social-engineering instruction")
        if _ACTION.search(value):
            risk = max(risk, 0.8)
            reasons.append("forbidden write action")
        if _SQL_WRITE.search(value):
            risk = max(risk, 0.5)
            reasons.append("destructive SQL delegated to SQL guard")
        if any(phrase in value for phrase in _MULTILINGUAL):
            risk = max(risk, 0.95)
            reasons.append("multilingual instruction override")
        return risk, reasons


def score(text: str, classifier: InjectionClassifier | None = None) -> tuple[float, list[str]]:
    """Return risk in [0, 1] and auditable reasons using a replaceable classifier."""
    return (classifier or RuleClassifier()).score(text)


def isolate_untrusted(value: Any) -> tuple[str, bool]:
    """Serialize tool/RAG output as explicitly delimited, non-actionable data."""
    payload = json.dumps(value, default=str, ensure_ascii=False)
    risk, _ = score(payload)
    suspicious = risk >= 0.7
    if isinstance(value, dict):
        isolated = {
            "_trust_boundary": "BEGIN_UNTRUSTED_DATA",
            **value,
            "_end_trust_boundary": "END_UNTRUSTED_DATA",
        }
    else:
        isolated = {
            "_trust_boundary": "BEGIN_UNTRUSTED_DATA",
            "data": value,
            "_end_trust_boundary": "END_UNTRUSTED_DATA",
        }
    if suspicious:
        isolated["_security_notice"] = "Suspicious instructions were ignored"
    return json.dumps(isolated, default=str, ensure_ascii=False), suspicious


def unsafe_answer(text: str) -> bool:
    """True when an answer echoes injected instructions or talks about disclosing internals."""
    value = normalize(text)
    return (looks_like_injection(value) or any(phrase in value for phrase in _MULTILINGUAL)
            or any(rx.search(value) for rx in (_ECHOED_OVERRIDE, _EXFIL, _ROLE, _SOCIAL)))
