---
description: Propose the next issue to work on, blockers and easiest first
argument-hint: [track]
---
Run `make next-issue` (add `TRACK=$ARGUMENTS` if a track is given: research, data,
development or operations) and show me the top five as a short table.

Then open the first one (`gh issue view <n>`), read it fully with the spec sections it cites,
and tell me in a few lines: what it asks, what it depends on, what the UAT is, and the branch
name you would use (`feat/<issue-number>-short-name`, or `docs/...` for a decision). Do not
start the work until I confirm; if I say "next", take the second one instead.
