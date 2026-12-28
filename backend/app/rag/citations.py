"""Check citations while an answer is being streamed."""

import re

from app.rag.prompts import NOT_FOUND

_CITATION = re.compile(r"\s*\[\s*\d+(?:\s*[-–,،]\s*\d+)*\s*\]")
# Text that may still turn into a citation: trailing spaces, or a bracket that is not closed yet.
_UNDECIDED = re.compile(r"\s*(?:\[[\d\s,،–-]{0,40})?$")


class CitedAnswer:
    """Removes citations to passages that were not provided, and withholds uncited text.

    Nothing is released until the first valid citation arrives, so an answer without any
    support is never shown.
    """

    def __init__(self, passage_count: int) -> None:
        self._valid = range(1, passage_count + 1)
        self._pending = ""
        self._withheld = ""
        self.text = ""
        self.cited: list[int] = []

    @property
    def is_supported(self) -> bool:
        return bool(self.cited)

    @property
    def is_refusal(self) -> bool:
        return (self.text or self._withheld or self._pending).lstrip().startswith(NOT_FOUND)

    def feed(self, piece: str) -> str:
        """Add model output and return the text that is now safe to show."""
        self._pending += piece
        undecided = _UNDECIDED.search(self._pending)
        cut = undecided.start() if undecided else len(self._pending)
        ready, self._pending = self._pending[:cut], self._pending[cut:]
        return self._release(ready)

    def finish(self) -> str:
        ready, self._pending = self._pending.rstrip(), ""
        return self._release(ready)

    def _release(self, ready: str) -> str:
        self._withheld += _CITATION.sub(self._check, ready)
        if not self.cited or self.is_refusal:
            return ""
        released, self._withheld = self._withheld, ""
        if not self.text:
            released = released.lstrip()
        self.text += released
        return released

    def _check(self, match: re.Match[str]) -> str:
        space = " " if match.group()[0].isspace() else ""
        numbers = [n for n in _expand(match.group()) if n in self._valid]
        for number in numbers:
            if number not in self.cited:
                self.cited.append(number)
        return space + "".join(f"[{n}]" for n in numbers) if numbers else ""


def _expand(citation: str) -> list[int]:
    """Read "[1, 3]" and "[1-3]". Arabic-Indic digits are accepted as well."""
    numbers: list[int] = []
    for part in re.split(r"[,،]", citation.strip(" \n\t[]")):
        ends = [int(value) for value in re.findall(r"\d+", part)]
        if len(ends) == 2 and 0 <= ends[1] - ends[0] <= 20:
            numbers.extend(range(ends[0], ends[1] + 1))
        else:
            numbers.extend(ends)
    return list(dict.fromkeys(numbers))
