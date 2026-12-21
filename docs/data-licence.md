# Data licence note

This note explains the two licences in the repository. It is not legal advice and does not change the licence texts.

| What | Licence | File |
| --- | --- | --- |
| Source code: `gpa_bench/`, `scripts/`, `tests/`, `examples/`, `sdk-rubrics/`, build and CI files | Apache-2.0 | [LICENSE](../LICENSE) |
| Public tasks (`tasks/public`), fixtures, expected-order files, `tasks/MANIFEST.json`, personas, documentation, this note, the README | CC BY 4.0 | [LICENSE-DATA](../LICENSE-DATA) |

`REUSE.toml` assigns one of the two to every file, and a test (`tests/test_hygiene.py`) fails if a file has none.

## What you may do with the data

Copy, adapt and redistribute the tasks, personas and documents, including commercially, **if you credit the benchmark**, link the licence
and say what you changed. A suggested credit line: *"GPA-Bench public tasks, Gentlity, CC BY 4.0, https://github.com/gentlity/gpa-bench"*.
Code that reads the tasks is Apache-2.0 whatever data it processes.

## What is not covered

- **The held-out split** (110 tasks) is in a separate private repository and is **not licensed** by this repository. Their ids appear in
  some documents only as identifiers. Please do not try to reconstruct them.
- **Results and model outputs.** Transcripts, reports and result folders you produce belong to you; they contain outputs of third-party
  models, which are subject to those providers' terms. A shared results file contains verdicts and closed reason codes, not transcripts.
- **Names.** Every brand, shop, person, phone number and e-mail address in the tasks is fictional or on a reserved test domain
  (`example.test`). Any resemblance to a real person or business is a coincidence, and the tasks grant no trademark right.
- **Third-party software** installed with `uv sync` keeps its own licences.

## Using the benchmark for training

The public tasks are published so that agents can be tested. Training on the public split makes a score on it uninformative, so a result
should say whether the public tasks were used in training or tuning. The held-out split exists to catch this.
