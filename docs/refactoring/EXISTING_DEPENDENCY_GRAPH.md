# EXISTING DEPENDENCY GRAPH

Static graph inspected from declarations:

```mermaid
flowchart LR
 sources[a10_sources: config and Python] --> inputs[a10_inputs]
 inputs --> smoke[5 serialized smoke stages]
 smoke --> train[5 serialized train stages]
 train --> infer[5 serialized inference stages]
 infer --> analysis[a10_analysis]
 analysis --> complete[a10_complete]
 parents[Frozen five/eight-model parents] -. runtime reads .-> inputs
 originals[S10 original inputs] -. runtime reads .-> infer
```

Dotted edges are runtime reads, not independently declared file targets in this graph. tar_validate passes for the existing 19-target DAG. Full cross-entrypoint graph not reconstructed.

Execution time: 2026-12-09T13:53:21.297074+09:00. Input commit: 94081aac4af8c3542cef9675dadc331fe77645d4. Prompt scope: preserve thesis methods/results while refactoring and validating FUSE; promote only after all gates.
