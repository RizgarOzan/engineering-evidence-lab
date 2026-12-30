# Contribute to Engineering Evidence Lab

Useful corrections, independent reproductions and well-bounded experiments are welcome. The goal is to make a claim more testable, not to maximize commit or PR counts. Choose a case study you can reproduce before proposing a change.

1. Check [open issues](https://github.com/RizgarOzan/engineering-evidence-lab/issues) or describe a specific problem first; avoid duplicate work. For substantive architectural changes, discuss scope before implementing.
2. Fork the repo, create a topic branch, and follow the case README. Use fresh synthetic or appropriately licensed public data, never private receipts, recordings, credentials or account tokens.
3. Add a focused regression test that fails before a fix. Run the affected suite and `python -B tools/check_artifacts.py` from the root. For UI changes, follow [DESIGN.md](DESIGN.md) and run the [rendered checks](tools/ui-audit/README.md); inspect both mobile and desktop screenshots. Regenerate exported reports rather than editing generated evidence without source changes.
4. Report the exact commands, observed result, environment, known limitations and whether AI assistance was used. Do not submit generated claims or bulk cosmetic PRs. Review and understand your own patch.
5. Submit one small PR with a clear problem, method, tests and any evidence update. Keep third-party licenses intact. By submitting original contributions you agree to license them under the repository's MIT terms; identify third-party components separately.

## Good first investigations

- DocLab: add a new synthetic receipt layout and test field provenance under a different rotation pattern; compare against the existing extraction baseline.
- FrameCheck: demonstrate a malformed or truncated replay boundary with an independent fixture and regression test.
- QueueFoundry: reproduce a receiver-accepted/response-lost scenario against an idempotent local mock; document why external exactly-once cannot be inferred.
- EdgeBench: reproduce the digits classifier on another CPU, including accuracy and Python/JS parity; keep fresh timing separate from the committed reference run.

No contributor is required to use an AI tool. Contributions are reviewed on their evidence, correctness and maintainability, not quantity. Please keep discussion respectful and avoid posting secrets or personally identifiable test data.
