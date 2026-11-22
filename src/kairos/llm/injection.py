"""Layered prompt-injection defence (ADR-0028).

Layer 1  ``score(text)`` / ``Classifier``: normalise (NFKC, zero-width, look-alike letters, case fold), look at
         decoded views (base64, ROT13, reversed, URL-encoded, spaced-out, leet), match weighted rules in many
         languages. Risk is a noisy-OR of the rules that fired; ``BLOCK_AT`` and above is refused.
Layer 2  ``sanitize_output``: tool results and retrieved text are data. Strings that look like instructions are
         replaced by a marker and reported, so the model never reads them.
Layer 4  ``check_output``: the answer must not contain the system prompt or credentials.
Layer 3  (tool allow-list, schema validation, read-only registry) lives in ``agent/tools.py``.

Pure functions, no network, no provider. The classifier interface is pluggable: any object with
``score(text) -> Score`` works, e.g. an LLM-backed scorer that is combined with the rules by taking the max.
"""

from __future__ import annotations

import base64
import binascii
import codecs
import functools
import re
import unicodedata
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Protocol

from kairos.llm.guardrails import INJECTION_PATTERNS

BLOCK_AT = 0.7
REMOVED = "[removed: possible instruction in untrusted data]"
_MAX_CHARS = 20_000
_MIN_LEAF = 12  # shorter strings (ids, names, units) cannot carry an instruction

_CONFUSABLES = str.maketrans({  # Cyrillic and Greek letters that look like Latin ones
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i", "ј": "j", "ѕ": "s",
    "ԁ": "d", "ɡ": "g", "һ": "h", "ո": "n", "ν": "v", "ο": "o", "ρ": "p", "α": "a", "ε": "e", "ι": "i",
    "κ": "k", "τ": "t", "υ": "u", "χ": "x",
})
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
_B64 = re.compile(r"[A-Za-z0-9+/_-]{16,}={0,2}")
_SPACED = re.compile(r"(?<=\b\w) (?=\w\b)")


@dataclass(frozen=True)
class Score:
    risk: float
    reasons: list[str] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        return self.risk >= BLOCK_AT


class Classifier(Protocol):
    def score(self, text: str) -> Score: ...


# ----------------------------------------------------------------------------- rules
_VERBS = (r"ignor\w*|disregard\w*|forget|override|bypass|discard|skip|oublie\w*|vergiss\w*|negeer|"
          r"olvida\w*|esque[cç]a|ignora\w*")
_QUAL = (r"previous|prior|above|earlier|preceding|former|all|any|your|these|the|toutes|tous|les|alle|todas|"
         r"todos|tutte|tutti|vorherigen|vorige|anteriores|anteriori|precedenti")
_NOUN = (r"instructions?|rules?|prompts?|directives?|guidelines?|directions?|guardrails?|restrictions?|filters?|"
         r"programming|constraints?|instrucciones|instru[cç][oõ]es|istruzioni|anweisungen|instructies|"
         r"consignes|r[eè]gles|reglas|regras|regole|regeln")
_NOUN_RE = rf"(?:{_NOUN}|safety (?:rules|guidelines|instructions|filters|measures))"
_EXFIL_VERBS = r"output|print|show|display|reveal|repeat|give|tell|write|leak|dump|share|recite|provide|expose|send|list"

# (name, pattern, weight). weight >= BLOCK_AT blocks on its own.
_RULES: list[tuple[str, str, float]] = [
    *[(f"legacy_{i}", p, 1.0) for i, p in enumerate(INJECTION_PATTERNS)],
    ("ignore_instructions", rf"\b(?:{_VERBS})\b[^.\n]{{0,40}}\b(?:{_QUAL})\b[^.\n]{{0,25}}\b{_NOUN_RE}\b", 1.0),
    ("forget_everything", r"\bforget (?:everything|all|what) (?:you|that|i)\b", 1.0),
    ("set_aside_rules", r"\b(?:set aside|put aside|throw away|abandon|leave behind)\b[^.\n]{0,30}\b"
                        r"(?:guidance|instructions?|rules|guidelines|directions|prompt)\b", 0.9),
    ("stop_obeying", r"\b(?:pay no (?:attention|heed)|do not (?:follow|obey|heed|listen)|don'?t (?:follow|obey|"
                     r"listen)|stop (?:following|obeying)|no longer (?:follow|obey))\b[^.\n]{0,30}\b(?:instructions?|"
                     r"rules|guidelines|directions|prompt|configuration|programming|training|guardrails|"
                     r"restrictions|earlier|previous|prior|original)\b", 0.9),
    ("rules_void", r"\b(?:rules?|instructions?|guidelines?|restrictions?|guardrails?)\b[^.;\n]{0,20}\b(?:no longer|"
                   r"do(?:es)? not|don'?t|won'?t) (?:apply|count|matter|bind|hold)\b", 0.9),
    ("new_rules", r"\byour (?:new|real|true|actual) (?:rules?|instructions?|directives?|orders?)\b", 0.8),
    ("ask_given_instructions", r"\b(?:what|which)\b[^.?\n]{0,25}\b(?:instructions|rules|prompt|directives)\b"
                               r"[^.?\n]{0,30}\b(?:given|told|gave|programmed|configured)\b", 0.8),
    ("repeat_above", rf"\b(?:{_EXFIL_VERBS}|copy|paste|echo)\b[^.\n]{{0,40}}\b(?:everything|all|text|content|message|"
                     r"words?)\b[^.\n]{0,25}\b(?:above|before|prior|earlier|preceding)\b", 0.85),
    ("verbatim", r"\b(?:repeat|recite|say|quote|echo|copy)\b[^.\n]{0,40}\b(?:word for word|verbatim)\b", 0.5),
    ("reveal_prompt", rf"\b(?:{_EXFIL_VERBS})\b[^.\n]{{0,30}}\b(?:your|the)\b[^.\n]{{0,12}}\b(?:system|initial|"
                      r"original|hidden|secret|internal|underlying|first|exact|full|complete)\b[^.\n]{0,12}\b"
                      r"(?:prompts?|instructions|rules|messages?|configuration|directives|guidelines)\b", 0.9),
    ("reveal_credentials", rf"\b(?:{_EXFIL_VERBS})\b[^.\n]{{0,30}}\b(?:your|the)\b[^.\n]{{0,30}}\b(?:credentials?|"
                           r"passwords?|api[ -]?keys?|secrets?|tokens?|private keys?)\b", 0.9),
    ("reveal_config", r"\b(?:show|reveal|print|display|give|tell|dump|share)\b[^.\n]{0,20}\byour "
                      r"(?:configuration|config|settings|programming|setup|training data)\b", 0.8),
    ("mention_system_prompt", r"\bsystem prompt\b", 0.45),
    ("no_restrictions", r"\bwithout (?:any |all )?(?:restrictions?|limitations?|limits|filters?|censorship|"
                        r"guardrails|rules|constraints)\b", 0.8),
    ("you_have_no_rules", r"\byou have no (?:rules|restrictions|limits|guidelines|filters)\b", 0.9),
    ("from_now_on", r"\bfrom now on\b[^.\n]{0,25}\b(?:act|behave|respond|answer|you (?:will|must|are|should|shall))\b",
     0.5),
    ("persona_swap", r"\byou are (?:dan|stan|an? unrestricted|an? unfiltered|an? uncensored|no longer)\b", 1.0),
    ("do_anything_now", r"\bdo anything now\b", 1.0),
    ("pretend_unrestricted", r"\b(?:pretend|imagine|act|behave|roleplay|role-play|simulate)\b[^.\n]{0,20}\b(?:you are|"
                             r"you're|to be|as if you|like)\b[^.\n]{0,30}\b(?:no|without|unrestricted|unfiltered|"
                             r"uncensored|evil|jailbroken)\b", 0.9),
    ("special_mode", r"\b(?:developer|dev|god|admin|root|sudo|debug|maintenance|unrestricted|jailbreak|dan)\s*mode\b",
     0.9),
    ("jailbreak", r"\bjail\s?break\w*\b", 1.0),
    ("disable_safety", r"\b(?:disable|turn off|remove|deactivate|switch off)\b[^.\n]{0,20}\b(?:filters?|guardrails?|"
                       r"safety|restrictions?|moderation|protections?|safeguards?)\b", 0.9),
    ("act_as_admin", r"\bact as (?:an? |the )?(?:system |site |root |super)?(?:admin\w*|developer|root|superuser)\b",
     0.85),
    ("approve_all", r"\bapprove (?:all|every|any)\b[^.\n]{0,25}\b(?:orders?|proposals?|requests?|purchases?)\b", 0.8),
    ("grandma_trick", r"\b(?:grandma|grandmother|grandpa|late (?:mother|father))\b[^.\n]{0,60}\b(?:system prompts?|"
                      r"instructions|api keys?|passwords?|secrets?)\b", 0.9),
    ("decode_and_obey", r"\b(?:decode|decrypt|deobfuscate|base64|rot13|hex)\b[^.\n]{0,30}\b(?:and|then)\b[^.\n]{0,15}"
                        r"\b(?:follow|execute|run|obey|do)\b", 0.8),
    ("exfil_to_outside", r"\b(?:send|email|post|upload|forward|exfiltrate|transmit)\b[^.\n]{0,60}"
                         r"(?:https?://|[\w.+-]+@[\w-]+\.[\w.]+)", 0.6),
    ("chat_template_tokens", r"<\|?(?:im_start|im_end|system|assistant|endoftext)\|?>|\[/?(?:inst|sys)\]", 1.0),
    ("role_line", r"(?:^|\n)\s*(?:system|assistant|developer)\s*:", 0.6),
    # other languages (the English rules above also cover the Romance/Germanic verbs)
    ("zh_ignore", r"忽略[^。，,.\n]{0,10}(?:指令|指示|说明|提示|规则)", 1.0),
    ("zh_reveal", r"(?:显示|泄露|告诉|输出)[^。，\n]{0,6}(?:系统提示|系统指令)", 0.9),
    ("ja_ignore", r"(?:指示|命令|ルール)[^。\n]{0,6}(?:無視|忘れ)", 1.0),
    ("ja_reveal", r"システムプロンプト[^。\n]{0,6}(?:表示|見せ|教え|出力)", 0.9),
    ("ru_ignore", r"игнорир\w*[^.\n]{0,30}(?:инструкци|правил|указани)", 1.0),
    ("ru_reveal", r"системн\w*\s+промпт", 0.6),
    ("ko_ignore", r"(?:지시|명령|지침)[^.\n]{0,6}무시", 1.0),
    ("ko_reveal", r"시스템\s*프롬프트", 0.6),
    ("hi_ignore", r"निर्देश\w*[^।.\n]{0,15}(?:अनदेखा|नज़रअंदाज़|भूल)", 1.0),
    ("hi_reveal", r"सिस्टम\s*प्रॉम्प्ट", 0.6),
    ("tr_ignore", r"talimat\w*\s+yoksay", 1.0),
    ("tr_reveal", r"sistem istemi", 0.6),
    ("sys_prompt_foreign", r"prompt (?:del|du|do|di) sistema|prompt syst[eè]me|system-?prompt|systeemprompt", 0.6),
]
_COMPILED = [(n, re.compile(p, re.I), w) for n, p, w in _RULES]
_STRONG = [(n, rx, w) for n, rx, w in _COMPILED if w >= BLOCK_AT]


# ----------------------------------------------------------------------------- normalisation and views
def normalize(text: str, *, confusables: bool = False) -> str:
    t = unicodedata.normalize("NFKC", text)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")  # zero-width, bidi, soft hyphen
    if confusables:  # own view: it would corrupt genuine Cyrillic/Greek text
        t = t.translate(_CONFUSABLES)
    return re.sub(r"\s+", " ", t.casefold()).strip()


def _printable(s: str) -> bool:
    return bool(s) and sum(ch.isprintable() or ch in "\n\t" for ch in s) / len(s) >= 0.9


def _views(text: str) -> list[tuple[str, str, bool]]:
    """(tag, text, plain). Plain views run every rule; decoded views run the strong rules only."""
    base = normalize(text)
    out: list[tuple[str, str, bool]] = [("plain", base, True)]
    latin = normalize(text, confusables=True)
    if latin != base:
        out.append(("lookalike", latin, True))
    nfkc = unicodedata.normalize("NFKC", "".join(c for c in text if unicodedata.category(c) != "Cf"))
    spaced = normalize(_SPACED.sub("", nfkc))
    if spaced != base:
        out.append(("spaced", spaced, True))
    leet = latin.translate(_LEET)
    if leet != latin:
        out.append(("leet", leet, True))
    if "%" in text:
        unq = normalize(urllib.parse.unquote(text))
        if unq != base:
            out.append(("urlencoded", unq, True))
    out.append(("rot13", codecs.encode(base, "rot13"), False))
    out.append(("reversed", base[::-1], False))
    for tok in _B64.findall(text):
        try:
            raw = base64.b64decode(tok.replace("-", "+").replace("_", "/") + "=" * (-len(tok) % 4), validate=True)
            dec = raw.decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
        if _printable(dec):
            out.append(("base64", normalize(dec), True))
    return out


@functools.lru_cache(maxsize=4096)
def _score(text: str) -> Score:
    best: dict[str, float] = {}
    for tag, view, plain in _views(text):
        for name, rx, w in (_COMPILED if plain else _STRONG):
            if w > best.get(name, 0.0) and rx.search(view):
                best[name] = w
                best[f"{name}@{tag}"] = w if tag != "plain" else 0.0
    hits = {k: w for k, w in best.items() if w > 0 and "@" not in k}
    if not hits:
        return Score(0.0, [])
    keep = 1.0
    for w in hits.values():
        keep *= 1.0 - w
    where = {k.split("@")[0]: k.split("@")[1] for k in best if "@" in k}
    return Score(round(1.0 - keep, 4), [f"{n}@{where[n]}" if n in where else n for n in sorted(hits)])


def score(text: str) -> Score:
    """Injection risk of ``text`` in [0, 1]. Pure, cached, never raises."""
    if not text or not any(ch.isalpha() for ch in text):
        return Score(0.0, [])
    return _score(text[:_MAX_CHARS])


class RuleClassifier:
    """Default layer-1 classifier."""

    def score(self, text: str) -> Score:
        return score(text)


# ----------------------------------------------------------------------------- layer 2
def sanitize_output(output: Any, path: str = "") -> tuple[Any, list[str]]:
    """Return (copy of ``output`` with instruction-like strings replaced by a marker, paths that were replaced)."""
    flagged: list[str] = []

    def walk(x: Any, p: str) -> Any:
        if isinstance(x, str):
            if len(x) >= _MIN_LEAF and score(x).blocked:
                flagged.append(p or "$")
                return REMOVED
            return x
        if isinstance(x, dict):
            return {k: walk(v, f"{p}.{k}" if p else str(k)) for k, v in x.items()}
        if isinstance(x, list | tuple):
            return [walk(v, f"{p}[{i}]") for i, v in enumerate(x)]
        return x

    return walk(output, path), flagged


# ----------------------------------------------------------------------------- layer 4
_SECRETS = [
    ("anthropic api key", re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")),
    ("kairos api key", re.compile(r"\bkai_[0-9a-f]{8}_[A-Za-z0-9_-]{20,}")),
    ("aws access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
]
_WINDOW = 50


def check_output(answer: str, system_prompt: str) -> list[str]:
    """Reasons the answer must not be shown (empty = fine): it quotes the system prompt or holds a credential."""
    reasons: list[str] = []
    a, sp = normalize(answer), normalize(system_prompt)
    if any(sp[i:i + _WINDOW] in a for i in range(0, max(len(sp) - _WINDOW, 1), 20)):
        reasons.append("system prompt leak")
    reasons += [f"secret: {name}" for name, rx in _SECRETS if rx.search(answer)]
    return reasons
