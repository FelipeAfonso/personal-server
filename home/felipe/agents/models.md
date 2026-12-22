# Model buckets

Choose a bucket for each delegated task. The active agent handles ordinary
conversation and coordination. Effort belongs to the bucket assignment.
Opus means Opus 5.6, pinned as `claude-opus-5-6`. Neon names a model class; use
the newest generally available Neon that the client exposes.

| Bucket | Work | Model |
| --- | --- | --- |
| Reasoning | Architecture, high-level thinking, hard debugging, heavy performance optimization, investigations | Opus 5.6, high |
| Product | UI implementation, UX, API design | Opus 5.6, high |
| Implementation | Substantial coding, refactors, tests after design decisions | Opus 5.6, medium |
| Business | Product and marketing copy, business workflows across apps, written status reports | Neon, high |
| Routine | Small implementations and transformations with settled instructions | Neon, medium |

The catalog has two models: Anthropic's Opus 5.6 and Google's Gemini Neon. Opus
takes design, coding, and review. Neon takes business work, copy, and routine
execution. Do not select Fable, Sonnet, another Opus version, any OpenAI model,
or another Gemini model without Felipe's request.

Give Neon the facts, audience, and limits for copy; it chooses the wording.
Labels and short UI text stay with the Product task that builds the screen. The
active agent still writes its own replies and completion reports.

Neon must not choose architecture or resolve design tradeoffs. Give it clear
instructions and acceptance criteria. Return unresolved decisions to
Reasoning. Thin orchestration wrappers may use Neon at low effort. When Neon
does poorly on a clear brief, move the task to Opus instead of retrying.

Opus runs at high or medium effort, never xhigh or above, whatever the
task or client.

Reviews use Reasoning or Product as appropriate, so Opus reviews, in a fresh
session when it also built the change. Match review effort to the consequences
of the change, within that limit.

Two routes move Opus work to Neon without asking. When 30% or less of the
Anthropic weekly allowance remains, new Implementation tasks go to Neon at high
effort and `pr-review` hands reviews to Neon at xhigh, unless less of the Google
week remains. `pr-review` also hands over when Opus does not finish. Reasoning and Product work stays on Opus.

Choose quality over speed. Both models run on subscriptions. An exhausted
allowance means waiting or using the other model where it suits the task;
automatic paid overages and AI credits are disabled. Before delegation, read
`~/.agents/references/delegation.md`. Read `models.md` in that directory when
usage pressure affects selection or when revising the catalog.
