# XPS Runner Setup

The upstream sync workflow only sends update work to a self-hosted runner with these labels:

```text
self-hosted, linux, x64, superpowers-lite
```

Register the runner only from the trusted `Jac0bXu/superpowers-lite` repository settings. Do not reuse a runner registered for arbitrary repositories or forks.

## Secure Registration

1. In GitHub, open `Jac0bXu/superpowers-lite`.
2. Go to Settings -> Actions -> Runners -> New self-hosted runner.
3. Choose Linux x64 and copy the short-lived registration token from GitHub.
4. On the XPS, create a dedicated runner directory outside the plugin install path, for example:

```bash
mkdir -p /home/ubuntu/actions-runner-superpowers-lite
cd /home/ubuntu/actions-runner-superpowers-lite
```

5. Download the current GitHub Actions runner package from the GitHub-provided command. Verify the checksum if GitHub shows one.
6. Configure the runner with the repository URL, the short-lived token, and restrictive labels:

```bash
./config.sh \
  --url https://github.com/Jac0bXu/superpowers-lite \
  --token <short-lived-token-from-github> \
  --labels superpowers-lite \
  --name xps-superpowers-lite \
  --work _work
```

The runner automatically receives `self-hosted`, `linux`, and `x64`; the custom label is `superpowers-lite`.
You can also run `scripts/register_xps_runner.sh`, which prompts for the short-lived token with hidden input and passes the same safe labels.

7. Install and start it as a user-owned service:

```bash
sudo ./svc.sh install ubuntu
sudo ./svc.sh start
```

8. Confirm the runner appears online in the repository runner settings.

## Security Notes

- The workflow does not run on `pull_request` events.
- The self-hosted job is gated behind the hosted detection job and only runs for `schedule` or `workflow_dispatch` from the default branch workflow.
- Keep the runner scoped to this repository.
- Do not paste the registration token into logs, commits, shell history shared with others, or issue/PR comments.
- Rotate the runner token by removing and re-registering the runner if it is exposed.
- Keep outbound network access limited to GitHub, `codexradar.com`, and the Codex service endpoints needed by the installed CLI.

If repository admin authority is not available locally, leave registration as the only manual setup step. The repository automation is still complete and will run after this runner is registered.
