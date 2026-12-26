# Wave 2 progress (build)

- Merged: preparation (contracts section 14, `scripts/machine_lock.py`, `scripts/test_models.py`, shared helpers).
- Running: build agents dashboard, voice, unlock, google, smarthome (worktrees under `.claude/worktrees/`, markers `logs/done/w2-<name>-r1`).
- Merge order: unlock first, then the others as they finish.
- Stuck: nothing. Expected conflict: `tests/integration/` posts commands without a session and will fail once unlock is merged.
