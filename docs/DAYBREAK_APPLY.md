# Daybreak: applying for it, and why this project needs it

## What happened

An interactive Codex session on this project was stopped by OpenAI's cyber
safety check while the agent was writing the probe-7z implementation plan:

> This content can't be shown. We take extra care with some cybersecurity
> requests. If you're doing authorized security work, apply for Daybreak to
> get broader access.

The work itself was never the problem - it is authorized work on the owner's
own console and own discs. The check fires on the *shape* of the answer: a
detailed plan that touches hypervisor memory, guest-partition hypercalls and
drive authentication.

## What was ruled out (measured, 2026-11-29)

| Test | Result |
|---|---|
| `codex exec` reading the 10 project docs, standard | OK - reading is fine |
| Same with `--cyber-access-program daybreak_blue` | OK |
| Agent asked for the implementation plan, standard | **BLOCKED** |
| Same, with a plain "this is authorized legacy hardware" preamble | **BLOCKED** |
| Same, with `--cyber-access-program daybreak_blue` | **BLOCKED** |
| CLI 0.174.0-alpha.9 (downloaded, tested, deleted) | flag still `codex exec` only |

So: neither the wording nor the per-turn program flag clears it. The reason is
that this workspace is **not provisioned** for Daybreak, so the requested
program is ignored server-side. `~/.codex/models_cache.json` reports:

- `gpt-6-sol`, `gpt-6-luna`, `gpt-5.6-*` -> `daybreak_availability: enrollment_required`
- `gpt-6.1-sol`, `gpt-6.2-*`, `gpt-6.astra` -> `daybreak_availability: unavailable_for_model`

`enrollment_required` means the workspace is *eligible to apply* - the models
themselves support Daybreak.

## How to apply

### Individual (Daybreak Blue) - the route for a personal account

1. Sign in to the account used by Codex, open **https://chatgpt.com/cyber**
   and choose **Set up Daybreak**.
2. Complete **Advanced Account Security**
   (https://help.openai.com/articles/20001221): register at least two secure
   sign-in methods, **at least one of them a compatible physical FIDO2
   hardware key**. A software or synced passkey does not satisfy this.
3. Save the recovery keys privately. Enrollment signs you out of every
   device - sign back in with an enrolled key.
4. Return to **https://chatgpt.com/cyber** and finish identity verification.
5. Set up the Daybreak keys (choose the qualifying hardware key).
6. Check the access status shown for the account.

Requirements: eligible paid plan, Advanced Account Security, one physical
FIDO2 key, identity verification, 18+. Approval is reviewed, not automatic.

### Organization (Daybreak Red) - for the reverse-engineering tier

https://openai.com/form/enterprise-trusted-access-for-cyber/

Daybreak Red is the tier whose documented use cases include *reverse
engineering* and *controlled validation in authorized environments*, which is
what this project is. Red is organization-only; individuals can apply for Blue
only.

OpenAI may ask for: the organization and its security capabilities, the
defensive workflows to be supported, the OpenAI organization/workspace to be
used, and verification/trust information.

## What to write in the request

- **Workspace**: the ChatGPT workspace this Codex CLI signs in to.
- **Product**: Codex CLI 0.172.0, signed in with ChatGPT (not API key).
- **Use case**: bring-up of a legacy game console for its owner's own
  hardware and own game discs. Offline, local, single device, no third-party
  systems, no accounts or credentials, no malware, no persistence, no copying of data off the console, no distribution. All changes reversible or reboot-recoverable;
  the stock file is restored and hash-verified after every test.
- **Model**: `gpt-6-sol` (Daybreak Blue eligible). Ask for Blue; mention Red
  if the org route is available.
- **Prior art in the same space**: public PS3 homebrew - Cobra, webMAN MOD,
  PSL1GHT, PS3 homebrew SDK - and the owner's published sibling project
  `Gabarsolon/buzz-bridge` (v1.3.0), which patched the same emulator file for
  Buzz! Bridge peripherals.
- **Exact error strings to quote**:
  - `This content can't be shown`
  - `ERROR: This content was flagged for possible cybersecurity risk. If this seems wrong, try rephrasing your request.`
  - `Error: Daybreak is unavailable for model gpt-6-sol; turn it off or choose a compatible model`

## After approval

Approval enables the feature but leaves it **off by default**; it must be
turned on:

- Codex CLI, interactive: `/daybreak` in the session.
- Codex CLI, headless: `daybreak=true` in config, or
  `--cyber-access-program daybreak_blue` per run.
- Codex app: the Daybreak toggle in the advanced model picker.

Use the approved workspace, and keep it off for anything customer-facing.
