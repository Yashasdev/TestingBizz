"""A strategy's genome: the genes that evolve, and how they mutate and cross over."""
from __future__ import annotations

import random
import uuid
from dataclasses import asdict, dataclass, fields

# Every gene and the values it may take. Mutation swaps a gene to another value from its list.
GENES: dict[str, list[str]] = {
    "category": [
        "desk setup", "kitchen gadgets", "car accessories", "phone accessories",
        "bathroom organization", "travel gear", "cleaning tools", "bedroom upgrades",
    ],
    "angle": [
        "problem-solution", "things I regret not buying sooner", "price shock",
        "before/after", "TikTok made me buy it, honest review", "gift ideas",
        "Amazon vs expensive brand dupe", "ranking from worst to best",
    ],
    "hook_style": [
        "stop doing X", "POV text", "question", "number list", "bold claim",
        "you're using it wrong", "under $X challenge",
    ],
    "format": ["text slideshow", "listicle countdown", "single product spotlight", "comparison split"],
    "length_s": ["7", "15", "30"],
    "tone": ["deadpan", "hype", "cozy", "matter-of-fact"],
    "cta": ["link in bio", "comment LINK", "save this for later", "follow for part 2"],
    "slot": ["morning", "lunch", "evening"],
}

GENE_NAMES = list(GENES)


@dataclass
class Strategy:
    id: str
    parent_id: str = ""
    generation: int = 0
    status: str = "alive"          # alive | dead
    born: str = ""
    died: str = ""
    category: str = ""
    angle: str = ""
    hook_style: str = ""
    format: str = ""
    length_s: str = ""
    tone: str = ""
    cta: str = ""
    slot: str = ""
    mutation_note: str = ""        # which genes changed from the parent
    tracking_id: str = ""          # Amazon tracking tag credited for this strategy's sales
    origin: str = "seed"           # seed | child | cross | immigrant

    def genes(self) -> dict[str, str]:
        return {g: getattr(self, g) for g in GENE_NAMES}

    def to_row(self) -> dict[str, str]:
        return {k: str(v) for k, v in asdict(self).items()}

    @classmethod
    def from_row(cls, row: dict[str, str]) -> "Strategy":
        names = {f.name for f in fields(cls)}
        kw = {k: v for k, v in row.items() if k in names}
        kw["generation"] = int(kw.get("generation") or 0)
        return cls(**kw)

    def describe(self) -> str:
        g = self.genes()
        return (f"{g['angle']} about {g['category']}, {g['hook_style']} hook, {g['format']}, "
                f"{g['length_s']}s, {g['tone']} tone, CTA '{g['cta']}', posted {g['slot']}")


def new_id(prefix: str = "s") -> str:
    return f"{prefix}{uuid.uuid4().hex[:8]}"


def random_strategy(rng: random.Random, today: str, origin: str = "seed") -> Strategy:
    s = Strategy(id=new_id(), born=today, origin=origin)
    for g, options in GENES.items():
        setattr(s, g, rng.choice(options))
    return s


def mutate(parent: Strategy, rng: random.Random, today: str, n_genes: int | None = None) -> Strategy:
    """Copy the parent and change one or two genes."""
    n = n_genes or rng.choice([1, 1, 2])
    child = Strategy(
        id=new_id(), parent_id=parent.id, generation=parent.generation + 1,
        born=today, origin="child", **parent.genes(),
    )
    changed = []
    for g in rng.sample(GENE_NAMES, n):
        options = [v for v in GENES[g] if v != getattr(parent, g)]
        if options:
            new = rng.choice(options)
            changed.append(f"{g}: {getattr(parent, g)} -> {new}")
            setattr(child, g, new)
    child.mutation_note = "; ".join(changed)
    return child


def crossover(a: Strategy, b: Strategy, rng: random.Random, today: str) -> Strategy:
    """Take each gene from one of two winning parents."""
    child = Strategy(
        id=new_id(), parent_id=f"{a.id}+{b.id}",
        generation=max(a.generation, b.generation) + 1, born=today, origin="cross",
    )
    from_b = []
    for g in GENE_NAMES:
        src = b if rng.random() < 0.5 else a
        setattr(child, g, getattr(src, g))
        if src is b and getattr(a, g) != getattr(b, g):
            from_b.append(g)
    child.mutation_note = f"cross of {a.id} and {b.id}; from {b.id}: {', '.join(from_b) or 'none'}"
    return child
