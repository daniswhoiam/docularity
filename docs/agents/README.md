# Agent role definitions

`docs/working-agreement.md` refers to three subagent roles under `.claude/agents/`:
`adapter-builder`, `scorer-reviewer` and `integrity-auditor`. That directory did
not exist when the work started, and the agent harness does not let an agent
create files there (it is protected configuration). The definitions are
therefore kept here, in the form `.claude/agents/` expects.

To install them, copy the three files:

    mkdir -p .claude/agents && cp docs/agents/adapter-builder.md \
        docs/agents/scorer-reviewer.md docs/agents/integrity-auditor.md .claude/agents/

Until then the roles are filled by general agents on Opus that are given these
texts as their brief, which is how milestones M0 and M1 were built and reviewed.
