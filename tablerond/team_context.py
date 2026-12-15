"""Scoped instructions, owner-approved skills and isolated meeting inputs for simulation."""
from __future__ import annotations

from dataclasses import dataclass

from .team_policy import TOOLS, number, require

ORDER = ("owner", "project", "team", "group", "participant", "task")


@dataclass(frozen=True)
class Material:
    text: str
    sources: frozenset[str]

    def visible(self, recipients, consent):
        return bool(self.sources) and all(set(recipients) <= consent.get(key, set()) for key in self.sources)

    @classmethod
    def derived(cls, text, inputs):
        items = tuple(inputs)
        sources = frozenset().union(*(item.sources for item in items)) if all(i.sources for i in items) else frozenset()
        return cls(text, sources)


@dataclass(frozen=True)
class Rule:
    scope: str
    source: str
    key: str
    value: str


def instructions(rules):
    """Structured bindings only. Natural-language contradictions need owner review."""
    effective, conflicts = {}, []
    for rule in sorted(rules, key=lambda x: ORDER.index(x.scope)):
        require(rule.source and rule.key and rule.value, "missing instruction source or binding")
        previous = effective.setdefault(rule.key, rule)
        if previous.value != rule.value:
            conflicts.append((previous, rule))
    return effective, tuple(conflicts)


@dataclass(frozen=True)
class Skill:
    name: str
    version: int
    purpose: str
    content: Material
    projects: frozenset[str]
    inputs: frozenset[str] = frozenset()
    tools: frozenset[str] = frozenset()
    rules: tuple[Rule, ...] = ()


class Library:
    def __init__(self):
        self.approved = {}
        self.revoked = set()
        self.pins = {}

    def approve(self, skill: Skill):
        key = skill.name, skill.version
        require(skill.name and number(skill.version) and skill.purpose and skill.content.text and
                skill.projects and skill.tools <= TOOLS and key not in self.approved, "invalid skill version")
        require(all(r.scope == "participant" and r.source in skill.content.sources for r in skill.rules),
                "skill instruction source")
        self.approved[key] = skill

    def preview(self, name, version):
        return sorted(k for k, pins in self.pins.items() if name in pins and pins[name] != version)

    def revoke(self, key):
        require(key in self.approved, "unknown skill")
        self.revoked.add(key)
        affected = [k for k, pins in self.pins.items() if pins.get(key[0]) == key[1]]
        for k in affected:
            del self.pins[k][key[0]]
        return affected

    def context(self, seat, task, project, consent, rules, tools, *, add=None):
        pins = self.pins.get((seat, task), {}).copy()
        if add:
            pins[add[0]] = add[1]
        skills = []
        for key in pins.items():
            skill = self.approved.get(key)
            require(skill and key not in self.revoked and project in skill.projects, "skill unavailable")
            require(skill.content.visible([seat], consent) and
                    all(seat in consent.get(source, ()) for source in skill.inputs), "skill disclosure")
            skills.append(skill)
        effective, conflicts = instructions([*rules, *(r for s in skills for r in s.rules)])
        missing = frozenset().union(*(s.tools for s in skills)) - tools
        if add:
            require(not conflicts, "instruction conflict")
            self.pins[seat, task] = pins
        return dict(skills=tuple(skills), pins=tuple(pins.items()), effective=effective,
                    conflicts=conflicts, missing=missing)


class Meeting:
    """The run admits each participant dispatch and supplies current consent separately."""
    def __init__(self, mode, question, people, inputs, calls, decider, output, consent):
        require(mode in ("discuss", "ask", "blind") and question.text.strip() and output.strip(), "meeting")
        require(people and len(set(people)) == len(people) and decider in people, "participants")
        require(number(calls) and calls >= len(people), "meeting budget")
        require(all(x.visible(people, consent) for x in (question, *inputs)), "meeting disclosure")
        self.mode, self.question, self.people, self.inputs = mode, question, tuple(people), (question, *inputs)
        self.remaining, self.decider, self.output = calls, decider, output
        self.answers, self.pending = [], set()
        self.decision = None

    def view(self, seat, consent):
        require(seat in self.people and all(x.visible([seat], consent) for x in self.inputs), "meeting disclosure")
        show = self.mode == "discuss" or self.closed()
        return self.inputs + tuple(answer for _, answer in self.answers if show and answer.visible([seat], consent))

    def closed(self):
        return not self.pending and (not self.remaining or
                                    (self.mode != "discuss" and len(self.answers) == len(self.people)))

    def check(self, seat):
        require(not self.closed() and self.remaining and seat not in self.pending, "meeting closed or busy")
        if self.mode != "discuss":
            require(all(old != seat for old, _ in self.answers), "duplicate answer")
        else:
            require(not self.pending and seat == self.people[len(self.answers) % len(self.people)], "discussion order")

    def admit(self, seat, consent):
        self.check(seat)
        inputs = self.view(seat, consent)
        self.remaining -= 1
        self.pending.add(seat)
        return inputs

    def submit(self, seat, answer):
        require(seat in self.pending, "no active meeting turn")
        self.pending.remove(seat)
        self.answers.append((seat, answer))

    def conclude(self, seat, decision, dissent):
        require(self.closed() and seat == self.decider and not self.decision and decision.strip(), "decision")
        self.decision = decision, dissent
