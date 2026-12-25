# Decision records

Short notes written *when a decision is made*, not reconstructed afterwards.
Reconstruction produces a story; contemporaneous notes produce recall.

Write one only when there was a real alternative that was rejected. A choice
with no alternative is not a decision and does not need a file.

Five sentences is a normal length. These are not documentation.

## Format

```markdown
# 0003 - Short imperative title

Date: YYYY-MM-DD
Status: accepted | superseded by 0007

## Context
What was true that forced a choice.

## Decision
What was chosen.

## Consequences
What this costs, and what it rules out.
```

Number in the order written, not the order decided.

## Not yet recorded

Decisions already made on this project that have no record. Numbers get
assigned when each is written.

- [ ] A separate repository with clean history, rather than making the working
      repository public
- [ ] All generated output excluded from version control pending a retention
      policy
- [ ] Wrapped-style reporting deferred; library profile built from the snapshot
      export instead
- [ ] The Power BI `.pbix` omitted from the repository
- [ ] Diagnosis separated from remediation — no script in this repository
      writes to a music file
