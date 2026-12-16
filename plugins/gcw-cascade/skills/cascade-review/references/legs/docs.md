# Aspect: documentation and specifications

The document questions stay in the brief of every leg: every specialist reports a document defect it meets. You are the specialist: every document of the pack is read against the code, requirement by requirement. Every answer is "checked, holds" with its evidence, or a finding.

## Scope

Every requirement of every specification against the code: is each requirement, invariant and allowance implemented as written; is anything implemented that the specifications forbid or never describe. Every document against the behaviour: the readme and the integration guide; the changelog, by the project's own criterion for an entry; the threat models — are the countermeasures true, the residuals true, the pinned test names real; the decision records; the release documentation; the profiles. The reference of the exported identifiers and of the embedder-facing packages. Cross-references and anchors. Consistent terminology. The release scripts against their specification.

## Detection questions

Text against behaviour

1. Take each factual statement — the order of steps, a list of packages, an exit code, the name of an identifier, a default: does the code do exactly that today?
2. Where a number or a command is claimed: run it and compare.
3. Is each printed summary computed from the source of truth, or written by hand?
4. Does each comment state the precondition, the order or the meaning the code really has?

References

5. Does every referenced file, make target, script, test name, section number, issue number and identifier exist and resolve uniquely? Search each one.
6. Is each cited number the item meant — compare it with its neighbours?
7. After a wording is corrected: does the old term survive in code comments, registries and tests?

Normative documents

8. For each defined term and each requirement: do all statements that use it, in all normative documents, agree?
9. Does every material named in one document have an owner named in the right other document?
10. After a contradiction is resolved: is the corrected wording applied to every artefact that repeated the old one?

Trace of a change

11. For every change since the last release: is there a changelog entry, by the project's criterion?
12. For every security fix: a countermeasure or a residual in the threat model?
13. Do status lines, banners and comments describe the new state — and does the sibling's document carry the same guarantee?

Silence

14. Which requirement that the code relies on was never written down? Report it as a dispute for an owner decision; a reviewer does not decide it.
