# Model buckets and expected usage

This describes Felipe's agreed routing policy as of December 22, 2026.
Opus is pinned to 5.6. Neon names a class and resolves to its newest version.
Usage estimates follow the assignments; they are not measured calls, tokens,
costs, or vendor capability claims. Actual usage depends on task mix and
available allowance.

| Bucket | Model | Typical work |
| --- | --- | --- |
| Reasoning | Opus 5.6, high | Architecture, high-level thinking, hard debugging, heavy performance optimization, investigations, substantive technical review |
| Product | Opus 5.6, high | UI implementation, UX, API design, user-facing review |
| Implementation | Opus 5.6, medium | Substantial coding, refactors, tests once design decisions are settled |
| Business | Neon, high | Product and marketing copy, business workflows across apps, written status reports |
| Routine | Neon, medium | Small implementations and transformations with settled instructions and acceptance criteria |

Opus is expected to carry most of the volume: difficult decisions, Product
work, coding, and review. Neon handles business work, copy, routine
execution, and low-effort wrappers. OpenAI models and Sonnet left the catalog
on November 23, 2026. Opus 5.6 replaced Fable on December 22, 2026,
and took Implementation from Neon the same day.

Neon never takes high-level thinking. It returns unresolved decisions to
Reasoning. Its one review role is the `pr-review` fallback at xhigh effort,
used when 30% or less of the Anthropic weekly allowance remains or Opus
does not finish. New Implementation tasks move to Neon under the same limit,
unless less of the Google week remains.

Each model has its own subscription and weekly window. Actual quota
exhaustion means waiting, or Opus taking Business or Routine work that
cannot wait. Automatic paid overages and AI credits remain disabled.

Shared quota pools and stale readings need explicit handling. See
[models.md](models.md) for selection rules and [delegation.md](delegation.md)
for client mechanics. PR review is routed automatically by the `pr-review`
skill, which reads both weekly allowances; the caller routes everything else.
