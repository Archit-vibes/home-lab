# Wave 0 summary

## Build

- Task: test the reporting chain (orchestrator, one build-agent, merge). No product code.
- Result: chain worked. Details in [chain-test.md](chain-test.md).
- Checked: worker commit `9a68548` (one file, author and committer correct), `--no-ff` merge, worktree and branch removed, timing script start and stop.
- Unexpected: the text of `CLAUDE.md` was not in the context of the worker (its own statement) or of the build orchestrator at start. The orchestrator read the file; the worker did not.
- Not tested: there is no test suite yet, so no tests ran after the merge. Nothing was pushed.
- Left alone: untracked `h.text` in the main checkout, not created by this wave's agents.
