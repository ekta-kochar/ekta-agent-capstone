"""Private, local evidence matching. Preserve original offsets for every quote."""
import re
import unicodedata

from .schemas import Skill

# A soft hyphen is discretionary. A visible wrap hyphen can also be part of a name.
_UNITS = re.compile(r"[-\u2010\u00ad][ \t]*\r?\n[ \t]*|\s+|.[\u0300-\u036f]*", re.S)
_DASHES = str.maketrans("‐‑‒–—−", "------")
_INVISIBLE = {"\u00ad", "\u200b", "\ufeff", "\u2060"}


def _index(text, join=True):
    chars, offsets = [], []
    for m in _UNITS.finditer(text):
        unit = m.group()
        if unit in _INVISIBLE:
            continue
        if unit.isspace():
            value = " "
        elif "\n" in unit:
            value = "" if join or unit.startswith("\u00ad") else "-"
        else:
            value = unicodedata.normalize("NFKC", unit).translate(_DASHES)
        for c in value:
            chars.append(c)
            offsets.append(m.span())
    return "".join(chars), offsets


def clean_label(label):
    return _index(label)[0].strip()


class EvidenceIndex:
    def __init__(self, source):
        self.source = source
        self.views = [_index(source)]
        if re.search(r"[-‐][ \t]*\r?\n", source):
            self.views.append(_index(source, join=False))

    def match(self, label):
        return next((item for item, _, _ in self.occurrences(label)), None)

    def occurrences(self, label):
        if not isinstance(label, str) or len(label) > 100:
            return None
        name = clean_label(label)
        if not name or not any(ch.isalnum() for ch in name):
            return None
        # Preserve punctuation and boundaries: Java != JavaScript, C != C++ or C#.
        pattern = re.compile(rf"(?<![\w+#]){re.escape(name)}(?![\w+#])", re.I)
        for text, offsets in self.views:
            for match in pattern.finditer(text):
                start = offsets[match.start()][0]
                end = offsets[match.end()-1][1]
                quote = self.source[start:end]
                if match.group().casefold() != name.casefold():
                    continue
                if re.search(r"\b(?:never used|no experience (?:in|with)|not proficient in) $",
                             text[:match.start()], re.I):
                    continue
                yield Skill(skill=match.group(), evidence=quote), start, end
        return None
