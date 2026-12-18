# agentforge-consumer-sample

Minimal consumer repository for [agentforge](https://github.com/mirelesDavid/agent-orchestration). Agentforge writes gitignored snippets under `generated/` in `TARGET_DIR` and can open `agentforge-*` pull requests when `GITHUB_REPOSITORY` and `GITHUB_TOKEN` are set.

This directory is a **template**, not a runnable forge checkout. Use one of these paths to get a real consumer clone on disk:

1. **Local smoke (no GitHub):** from the forge clone, run `scripts/init-consumer-target.sh` and use the printed absolute `TARGET_DIR`. See [docs/consumer-sample-target.md](../../docs/consumer-sample-target.md).
2. **GitHub consumer:** create an empty repository (for example `you/agentforge-consumer-sample`), copy this `.gitignore` and this README, push to `main`, then clone and set `TARGET_DIR` to that clone. Step-by-step setup is in [docs/consumer-checkout-setup.md](../../docs/consumer-checkout-setup.md).

`TEST_COMMAND` examples that assume this layout are in [docs/consumer-test-command.md](../../docs/consumer-test-command.md).