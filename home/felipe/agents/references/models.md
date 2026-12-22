# Model selection and usage limits

The five buckets in the global instructions are the current routing policy.
Opus 5.6 holds Reasoning, Product, and Implementation. Neon holds Business and
Routine.
Use the model and effort for the task's bucket. Opus runs at high or
medium, never xhigh or above. Explicit user restrictions still apply.

## Weekly allowance

Each model runs on its own subscription with its own weekly window: Opus on
the Anthropic one, Neon on the Google AI one through Antigravity. Use the
weekly window, not session tokens or a short-window percentage. Thirty
percent remaining means 70% used. Consider reset times and any other
applicable limit before selecting a worker. A reported shared pool applies to
every model known to use it; switching models does not create allowance.
Google reports one pool for all Gemini models.

Use current provider data when available, or a recent user-supplied reading.
`~/.agents/skills/pr-review/scripts/agent-usage` reads both weekly windows:
Anthropic's from a one-word Claude prompt, Google's from the Antigravity
CLI's `/usage` command, which runs no model. Keep the source and observation
time with any cached figure. Missing, expired, or stale data means unknown,
not exhausted or unlimited. When usage is unknown, follow the bucket table,
and disclose the uncertainty if it affects the decision.

Two routes are automatic. The `pr-review` skill sends reviews to Opus; Neon at
xhigh effort takes the review when 30% or less of the Anthropic week remains,
or when Opus does not finish. New Implementation tasks go to Neon at high
effort under the same 30% limit, unless less of the Google week remains. No
script enforces that one, so run `agent-usage` before delegating substantial
Implementation work. Other delegation stays a judgment made with this guidance.

A low allowance does not move Reasoning or Product work to Neon. When the
Anthropic allowance is spent, wait for the reset or ask Felipe. When the
Google allowance is spent, Opus may take Business or Routine work that cannot
wait. Keep a healthy ongoing worker on its task. On a confirmed quota
failure, preserve its progress and hand off or report the reset time, then
continue independent work. Automatic paid overages remain disabled:
no API keys, and Antigravity's `useG1Credits` setting stays off. User
overrides can specify a model, reserve, or restriction.

## Scope and review

Business covers copy, workflows across business apps, and written status
reports. Neon chooses the wording and the caller checks the facts. Sending or
publishing the result needs its own authorization.

Routine executes settled instructions with acceptance criteria. It can
implement a small script or an agreed data transformation. Neon cannot make
high-level decisions, design architecture, or perform substantive review
outside the `pr-review` fallback. Return such decisions to Reasoning.

Reviews use the appropriate task bucket. Since Opus holds both review
buckets and writes most code, independence comes from a fresh session that did not write the
change. Poor results from Neon justify moving the task to Opus, not
repeated attempts.

Never select an unlisted model without Felipe's authorization. Read
[delegation.md](delegation.md) for identifiers and client mechanics.
