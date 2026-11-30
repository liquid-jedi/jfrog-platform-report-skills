# Installation

The installed skill name is `jfrog-platform-report`. APM is the recommended method
because it pins the package and records the selected agent targets.

## 1. Install prerequisites on macOS

```bash
brew install python git jfrog-cli apm
```

Verify the tools and configure at least one JFrog instance:

```bash
python3 --version
git --version
jf --version
apm --version
jf config add
jf config show
```

Python 3.11 or later is required. For live reporting, install the official JFrog plugin
for the agent that will run the report. The plugin is the recommended distribution of
the required base JFrog Skill and includes supporting JFrog agent integrations. For Codex:

```bash
codex plugin marketplace add jfrog/codex-plugin
codex plugin add jfrog@codex-plugin
```

For Claude Code, start `claude`, open the plugin manager, and install
`jfrog@claude-plugins-official`. Follow the official host-specific JFrog plugin
instructions for other agents. The deterministic collectors use the JFrog CLI; the
agent uses the base JFrog Skill supplied by the plugin for supported operating guidance.

### Optional: JFrog Boost

Boost is not a reporting prerequisite. It can compact repetitive terminal and tool
output read by supported coding agents, but it does not accelerate JFrog API responses
or replace report pagination and validation. Boost is preview software, so review the
[official project and disclosure](https://github.com/jfrog/boost) before installation.

```bash
curl -fsSL https://boost.jfrog.com/install.sh | bash
boost init --dry-run
boost init
```

## 2. Install prerequisites in Windows WSL2

Run these commands inside the WSL terminal:

```bash
sudo apt update
sudo apt install -y git python3 python3-venv curl
curl -fL https://install-cli.jfrog.io | sh
curl -sSL https://aka.ms/apm-unix | sh
exec "$SHELL" -l
```

Verify and configure JFrog inside the same WSL environment:

```bash
python3 --version
git --version
jf --version
apm --version
jf config add
jf config show
```

Install and run the selected agent inside WSL so it can see the same JFrog CLI
configuration and report workspace.

## 3. Install with APM

These commands are the same on macOS and WSL:

```bash
mkdir -p ~/jfrog-platform-reporting
cd ~/jfrog-platform-reporting
apm init -y
apm install liquid-jedi/jfrog-platform-report-skills \
  --target claude,cursor,codex,gemini
apm deps list
apm audit
```

Use only targets available on the machine. If APM reports multiple harnesses, keep the
explicit target list. To make it persistent, add a top-level setting to `apm.yml`:

```yaml
targets:
  - claude
  - codex
  - cursor
  - gemini
```

The `liquid-jedi/...` value is the public GitHub package coordinate. It is not a JFrog
server ID or customer instance name.

## 4. Start an agent and invoke the skill

From the APM project directory, launch an installed CLI agent:

```bash
claude
```

or:

```bash
codex
```

For Cursor, open the folder in Cursor and start Agent chat. For Gemini CLI, run:

```bash
gemini
```

Then enter this prompt in the agent chat:

```text
Generate weekly JFrog Platform dashboard
```

## 5. First-run walkthrough

The skill asks one decision at a time. Public examples use only generic instance names.

1. **Choose an instance.** The skill lists every server from `jf config show`, for
   example `1. production (default)` and `2. staging`. Reply with the intended
   production instance number.
2. **Choose a period.** Accept the last completed Monday-to-Sunday week, request another
   completed week, or explicitly choose a partial current week. The recommended answer
   is the last completed week.
3. **Choose report scope.** `Full` is recommended. `Executive` is shorter. `Custom`
   exposes individual sections and the optional Forrester benchmark.
4. **Confirm timezone.** Accept the detected IANA timezone when it matches the team.
5. **Choose output location.** Accept `~/jfrog-platform-reports` unless a shared path is
   required.
6. **Choose first-run trend history.** If no validated weekly archives exist for this
   instance in the current calendar month, the skill lists earlier completed weeks that
   can still be collected and asks whether to backfill them. Choose `Yes` when the first
   report should already include week-over-week trends. Collection runs one week at a
   time and excludes future, partial and retention-expired weeks.
7. **Review the summary.** Confirm the instance, period, scope, timezone, destination
   and any approved backfill with `Y` before read-only collection begins.

## Generate a dashboard with selected sections

The stable build supports one-off section selection; the nightly build is not required.
Name the sections in the initial prompt:

```text
Generate a weekly JFrog Platform dashboard with only Artifactory, Xray and Curation sections
```

The agent validates the requested sections and does not ask for the scope again. To
choose interactively instead, use the normal prompt, select **Custom**, then select
**Artifactory**, **Xray** and **Curation**. The workflow collects and validates the
available evidence model, but the rendered dashboard contains only the selected sections.

## Alternative global Skills installation

This is separate from APM and requires Node.js:

```bash
npx skills add git@github.com:liquid-jedi/jfrog-platform-report-skills.git \
  -g --skill jfrog-platform-report
```

After installation, start the agent separately and use the invocation prompt above.

## Upgrade an APM project

Run one command from the directory containing `apm.yml`:

```bash
apm update liquid-jedi/jfrog-platform-report-skills \
  --target claude
```

Replace `claude` with the installed target, or provide a comma-separated target list.
When a top-level `targets` list is already saved in `apm.yml`, omit `--target`.

The manifest remains unpinned, while `apm.lock.yaml` records the exact commit deployed
to the project. For a legacy manifest containing `#v...`, follow the one-time migration
in [Troubleshooting](TROUBLESHOOTING.md#an-existing-installation-is-pinned-to-an-older-tag).

Commit `apm.yml` and `apm.lock.yaml` together in a shared workspace.

## Test the modular nightly preview

The nightly channel is for evaluating reusable, file-based report profiles—not ordinary
section selection and not production reporting. Use the stable build for a one-off
Artifactory + Xray + Curation dashboard. Use the nightly only when testing a profile that
should repeatedly apply the same visible sections, optional collectors and supported
repository or JFrog Project scope. Normal unpinned APM installs and upgrades continue to
resolve the production-ready default branch. Nightly testers must opt in with the exact
immutable prerelease tag and use a separate APM project.

Create an isolated APM project:

```bash
mkdir -p ~/jfrog-platform-report-nightly
cd ~/jfrog-platform-report-nightly
apm init -y
```

Install nightly `v1.7.0-nightly.20261118.2` for one installed agent:

```bash
apm install liquid-jedi/jfrog-platform-report-skills#v1.7.0-nightly.20261118.2 \
  --target claude
apm deps list
apm audit
```

Replace `claude` with the installed target. Start the selected agent from the same
directory and enter:

```text
Generate weekly JFrog Platform dashboard using the github-engineering profile
```

The example profile, supported scope types and current limitations are maintained on the
[`nightly/customization-profiles`](https://github.com/liquid-jedi/jfrog-platform-report-skills/tree/nightly/customization-profiles)
branch. Copy the example profile to a customer-owned path before editing it.

Remove the nightly package from the isolated project:

```bash
apm uninstall liquid-jedi/jfrog-platform-report-skills
apm deps list
```

Uninstalling the Skill does not delete generated reports or customer-owned profile
files. The immutable build is published as a
[GitHub prerelease](https://github.com/liquid-jedi/jfrog-platform-report-skills/releases/tag/v1.7.0-nightly.20261118.2).

## Platform compatibility

| Platform | Status | Notes |
|---|---|---|
| macOS | Supported | Primary development platform |
| Linux | Supported | Python 3.11 or later and JFrog CLI required |
| Windows with WSL2 | Supported | Install the CLI, APM and agent inside WSL |
| Native Windows | Best effort | WSL avoids agent and shell differences |
