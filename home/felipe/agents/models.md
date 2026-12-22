# Model buckets

Choose a bucket for each delegated task. The active agent handles ordinary
conversation and coordination. Effort belongs to the bucket assignment.
Opus means Opus 5.6, pinned as `claude-opus-5-6`. Neon names a model class; use
the newest generally available Neon that the client exposes.

| Bucket | Work | Model |
| --- | --- | --- |
| Reasoning | Architecture, high-level thinking, hard debugging, investigations | Opus 5.6, high |
| Product | UI implementation, UX, product copy, API design | Opus 5.6, high |
| Implementation | Substantial coding, refactors, tests after design decisions | Neon, high |
| Routine | Small implementations and transformations with settled instructions | Neon, medium |

The catalog has two models: Anthropic's Opus 5.6 and Google's Gemini Neon. Opus
takes the complex work and Neon takes everything below it. Do not select
Fable, Sonnet, another Opus version, any OpenAI model, or another Gemini model
without Felipe's request.

Neon must not choose architecture or resolve design tradeoffs. Give it clear
instructions and acceptance criteria. Return unresolved decisions to
Reasoning. Thin orchestration wrappers may use Neon at low effort. When Neon
does poorly on a clear brief, move the task to Opus instead of retrying.

Opus runs at high or medium effort, never xhigh or above, whatever the
task or client.

Reviews use Reasoning or Product as appropriate, so Opus reviews, in a fresh
session when it also built the change. Match review effort to the consequences
of the change, within that limit. `pr-review` may hand a review to Neon at xhigh effort when 30%
or less of the Anthropic weekly allowance remains, or when Opus does not
finish. That is the only automatic route from an Opus bucket to Neon.

Choose quality over speed. Both models run on subscriptions. An exhausted
allowance means waiting or using the other model where it suits the task;
automatic paid overages and AI credits are disabled. Before delegation, read
`~/.agents/references/delegation.md`. Read `models.md` in that directory when
usage pressure affects selection or when revising the catalog.
