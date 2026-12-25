# Repository agent guidance

Read [docs/AGENT-HANDOFF.md](docs/AGENT-HANDOFF.md) and the [4D5A physical acceptance](docs/4d5a-handoff.md) before modifying this project. V4 4D5A is the current single-device accepted IPS-only milestone; V3, 4D56, 4D57, 4D58 and 4D59 are historical stages.

- Preserve stock main 0.89, receiver 0.67, the verified V4 modes and recovery evidence. No unapproved main merge, physical flashing, storage upload, real monitor session, startup or system change. An offline test or user-supplied hash alone is not physical authorization.
- Public V4 physical tools are gated. The developer's single-device acceptance does not authorize other devices. Never distribute vendor firmware, proprietary artwork, private device receipts or reconstructed proprietary images/deltas. No raw PC key logging.
- Reuse the licensed original cat program; use lawful user-local assets. Native Fn behavior is not inferred from owner values. C/D monitor visuals are technical placeholders, not the approved final design.
- Work from the latest remote branch and verify the current HEAD/worktree. Keep immutable milestone tags and document exact tests, physical evidence and unverified boundaries. Do not force-push or rewrite published milestones.
