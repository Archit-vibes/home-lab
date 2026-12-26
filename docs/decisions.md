# Decision log

One entry per doubt that went up to an orchestrator, plus conflicts between the build prompt and the design doc.
Columns: who recommended it / who decided it (build orchestrator, quality orchestrator, top orchestrator, Archit).

## Conflicts: build prompt against design doc (the prompt wins)

| ID | Wave | Topic | Design doc | Build prompt (used) | Decided by | Undo |
| --- | --- | --- | --- | --- | --- | --- |
| C-01 | 0 | Phase 8 extras | Last phase of the build | Not built now | Archit | Add each as a skill folder later |
| C-02 | 0 | Look of the site | Full-screen graphic dashboard, light graphics | Plain and basic, placeholder images, display separate from logic | Archit | Redesign the display layer |
| C-03 | 0 | First smart devices | WiZ colour bulb and 16 A plug | WiZ tunable-white tube light and one plug, both simulated | Archit | Change the simulator's device profile |
| C-04 | 0 | Name in typed commands | "The phrase must begin with a personality's name" | Required when speaking, optional when typing | Archit | One check in the matcher |
| C-05 | 0 | Unclear command | "Offers the closest command or asks for a repeat" | Run nothing and suggest the closest command | Archit | Matcher reply text |

## Decisions

| ID | Wave | Doubt | Options | Choice | Why | Recommended by | Decided by | Undo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| D-001 | 0 | The GitHub repo is public, but the prompt says it must be private | Make it private / keep it public | Keep it public and push to it | Archit does not expect others to use it and may make it private later | top orchestrator recommended private | Archit | Change visibility in the GitHub settings; anything already pushed may have been copied |
| D-002 | 0 | Which commit agent worktrees start from | Remote default branch / local HEAD | Local HEAD (`worktree.baseRef: head`) | Nothing is pushed yet, so the remote has no code | top orchestrator | top orchestrator | Remove it from `.claude/settings.json` |
| D-003 | 0 | Which email goes on commits in a public repo | Global git email / GitHub no-reply address | No-reply address, for this repo only | Keeps a work email out of public history | top orchestrator | top orchestrator | `git config --local --unset user.email` |
| D-004 | 0 | Agents did not get `CLAUDE.md` automatically in the chain test | Copy the rules into every agent file / tell each agent to read the file first | Read the file first | One copy of the rules to maintain | build orchestrator raised it | top orchestrator | Edit the first line of each agent file |

## Model licences

| Model | Licence | Source | Checked on |
| --- | --- | --- | --- |
