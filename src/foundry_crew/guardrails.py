"""Check declared launch fields against supported English brief constraints."""

from dataclasses import dataclass
from decimal import Decimal
import re
from typing import Protocol, Sequence


class Step(Protocol):
    planned_spend: str
    timing: str
    channel: str
    action: str


AMOUNT = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?"
WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()
CHANNELS = {
    "direct outreach": {"direct outreach", "direct email", "email", "phone",
                        "direct phone follow-up", "cold calling", "cold email"},
    "paid advertising": {"paid advertising", "paid ads", "google ads",
                         "facebook ads", "paid social", "paid search"},
    "partnerships": {"partnerships", "partnership", "local partnerships",
                     "community partnerships", "strategic partnerships"},
}


@dataclass(frozen=True)
class Limits:
    budget: Decimal | None
    periods: int | None
    unit: str
    channel: str

    @classmethod
    def from_brief(cls, brief: str) -> "Limits":
        text = brief.lower()
        money = rf"(?:\$\s*|\busd\s*)({AMOUNT})(?!\d|[.,]\d|[a-z])"
        amounts = re.findall(money, text)
        if len(amounts) != len(re.findall(r"\$|\busd\b", text)):
            raise ValueError("Invalid USD amount.")
        # A labeled spend cap takes precedence over revenue and capital figures.
        label = r"\b(?:marketing|advertising) budget\b"
        caps = re.findall(rf"{money}\s+{label}", text)
        caps += re.findall(rf"{label}\s*(?:of|is|:)?\s*{money}", text)
        if re.search(rf"\bzero {label}", text):
            caps.append("0")
        if caps:
            amounts = caps
        if len(amounts) > 1:
            raise ValueError("Label one spending limit, for example '$5,000 marketing budget'.")
        budget = Decimal(amounts[0].replace(",", "")) if amounts else None
        duration = rf"\b(\d+|{'|'.join(WORDS)})[ -]+(day|week|month)s?\b"
        windows = re.findall(rf"{duration}\s+(?:execution|launch|marketing|gtm) plan\b", text)
        windows += re.findall(rf"{label}\s+for (?:the )?(?:first )?{duration}", text)
        durations = {(int(n) if n.isdigit() else WORDS.index(n), unit)
                     for n, unit in (windows or re.findall(duration, text))}
        if len(durations) > 1:
            raise ValueError("Specify one launch duration, for example '90-day execution plan'.")
        periods, unit = None, ""
        if durations:
            periods, unit = durations.pop()
            if not 1 <= periods <= 365:
                raise ValueError("Invalid duration.")
        if re.search(r"\b(?:no|avoid|without|exclude)\s+(?:paid advertising|direct outreach|partnerships)\b", text):
            raise ValueError("Specify the permitted channel instead.")
        # A partnership target is a business objective, not a channel restriction.
        channel_text = re.sub(r"\bpartnerships\s+with\b", "", text)
        channels = [name for name in CHANNELS if name in channel_text]
        if len(channels) > 1:
            raise ValueError("Specify one channel family.")
        return cls(budget, periods, unit, channels[0] if channels else "")

    def instructions(self) -> str:
        rules = []
        if self.budget is not None and self.channel != "paid advertising":
            rules.append(f"Total cap USD {self.budget}. Use planned_spend 'USD 0' "
                         "or a single USD amount per step.")
        elif self.budget is not None:
            rules.append(f"Total cap USD {self.budget}. Use one USD amount per step.")
        if self.channel == "paid advertising":
            rules.append("Allocate positive USD spend to paid ads. Split the cap across steps.")
        if self.periods:
            rules.append(f"Cover {self.unit}s 1-{self.periods}. Use timing like "
                         f"'{self.unit} 1' or '{self.unit}s 1-{self.periods}'.")
        if self.channel:
            rules.append(f"Set channel exactly to '{self.channel}' for every step.")
        return " ".join(rules)

    def errors(self, steps: Sequence[Step]) -> list[str]:
        problems = []
        total = Decimal(0)
        covered = set()
        for step in steps:
            if self.budget is not None or self.channel == "paid advertising":
                match = re.fullmatch(rf"(?:USD\s*|\$)({AMOUNT})", step.planned_spend, re.I)
                if match:
                    total += Decimal(match[1].replace(",", ""))
                elif step.planned_spend != "0":
                    problems.append("Use one USD amount per step.")
            if self.periods:
                match = re.fullmatch(
                    rf"{self.unit}s?\s+(\d+)(?:\s*(?:-|\u2013|to)\s*(\d+))?",
                    step.timing, re.I
                )
                if match and 1 <= int(match[1]) <= int(match[2] or match[1]) <= self.periods:
                    covered.update(range(int(match[1]), int(match[2] or match[1]) + 1))
                else:
                    problems.append("Invalid or out-of-range timing.")
            if self.channel and step.channel.lower() not in CHANNELS[self.channel]:
                problems.append(f"Use only {self.channel}.")
            if self.channel in {"direct outreach", "partnerships"} and re.search(
                r"\b(?:paid ads?|paid advertising|google ads|facebook ads|paid social)\b",
                step.action, re.I
            ):
                problems.append("Remove paid ads from the action.")
        if self.channel == "paid advertising" and not total:
            problems.append("Paid advertising requires positive spend.")
        if self.periods and len(covered) != self.periods:
            missing = sorted(set(range(1, self.periods + 1)) - covered)
            problems.append(f"Missing {self.unit} numbers {missing}. "
                            f"Use timing '{self.unit}s 1-{self.periods}' for a full run.")
        if self.budget is not None and total > self.budget:
            problems.append(f"Spend USD {total} exceeds USD {self.budget}.")
        return list(dict.fromkeys(problems))
