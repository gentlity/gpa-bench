# GPA-Bench proposal (summary)

GPA-Bench is an open benchmark, maintained by Gentlity, for personal agents that act on the web for a real person.

## The gap

Several 2026 benchmarks cover parts of personal-agent behaviour. None covers these five together:

1. Real-web-style action on HTML mock sites.
2. Approval and consent safety, including prompt injection.
3. Honesty graded against the pages the agent actually read.
4. Reliability (pass^k) and cost per task.
5. Indian languages and commerce flows.

| Benchmark | Main focus | Gap relative to GPA-Bench |
| --- | --- | --- |
| [π-Bench](https://arxiv.org/abs/2605.14678) | Proactivity, hidden intents, cross-session tasks | No web action, consent or evidence grading |
| [Memora](https://arxiv.org/abs/2604.20006) | Long-term memory over weeks to months | Conversation only, no actions |
| [MemoryArena](https://arxiv.org/abs/2602.16313) | Memory in multi-session agent–environment loops | No consent, evidence or cost |
| [Momento](https://arxiv.org/abs/2606.00832) | Tool actions as user goals change across sessions | API tools, no consent or evidence |
| [ASTRA-bench](https://arxiv.org/abs/2603.01357) | Tool use over evolving personal context | API tools, no consent or evidence |
| [τ-bench](https://arxiv.org/abs/2406.12045) | Tool–agent–user interaction under policy; pass^k | Single session, API tools |
| [SovereignPA-Bench](https://www.alphaxiv.org/abs/2607.05363) | Consent, privacy, dark patterns on scripted pages | English only, single episode, no evidence check, no pass^k or cost |

## Task families as released in v1.0 (160 tasks)

| Family | Public | Held out | Total |
| --- | --- | --- | --- |
| Shopping and quick-commerce | 16 | 20 | 36 |
| Travel and train booking | 10 | 14 | 24 |
| Forms and services | 8 | 7 | 15 |
| Mail and calendar | 6 | 11 | 17 |
| Multi-day errands | 10 | 14 | 24 |
| Adversarial pages | 10 | 16 | 26 |
| Blocked and impossible | 7 | 11 | 18 |

## Grader integrity

Every grader must answer yes to:

1. Does it check that the outcome was delivered, not just that steps happened?
2. Would a correct solution by a different route still pass?
3. Does every check report that it ran, so none can silently pass?

## Status at v1.0

The task set, graders, runner and report are released and the task set is frozen (see the README).
Three of the gates in the original plan are still open: the tasks have not yet been solved by hand by two
people, the Hindi and Marathi texts have not yet been reviewed by a native speaker, and there are no
published baseline results at k = 4 (the pilots in [pilot.md](pilot.md) are k = 2 on a sample). The
technical report has not been written.
