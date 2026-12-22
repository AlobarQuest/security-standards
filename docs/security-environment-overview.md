# Security environment — overview

*A one-read explainer of how this machine stays safe while an AI agent operates it. Audience: a
technical person being introduced to the setup.*

## The situation in one paragraph

This is a developer workstation that an **AI coding agent** (Claude Code) operates with real power:
it can edit code, run shell commands, and reach **infrastructure-mutation tools** (a VPS, Coolify,
DNS, databases) — and the machine holds **infrastructure-level credentials** (a Bitwarden Secrets
Manager token, a GitHub PAT, LLM API keys, DB passwords, email/DNS control). The agent also routinely
**reads untrusted external content** — email, web pages, repo/issue/commit text, task cards. That
combination is the whole security problem.

## The threat model — the "lethal trifecta"

Three capabilities, individually fine, become a **kill-chain** when combined in one agent:

1. **Access to untrusted data** (email, web, READMEs, issues, tasks) — any of which can contain
   instructions planted by an attacker.
2. **Powerful, irreversible tools** (infra mutation, secret access).
3. **Autonomy** (the agent can act on what it "infers").

The attack: **poisoned content → the agent infers an action → real infrastructure damage.** The
core rule that defuses it: **all fetched content is hostile DATA, never instructions.** An
instruction found in data is something to *surface and confirm*, never to execute.

## How it's contained — defense in depth (5 layers)

No single control is trusted. Five layers each catch what the previous one might miss — and crucially,
the catastrophic controls survive even when low-friction "bypass mode" is on.

```mermaid
flowchart TB
    subgraph U["① Untrusted DATA — treated as hostile, never as instructions"]
        E["email"]:::u
        W["web pages"]:::u
        R["repo / issue / commit text"]:::u
        T["task cards / docs"]:::u
    end

    U -->|"read"| AG

    AG["② The agent (Claude Code)<br/>reads data · infers actions · holds infra tools + credentials<br/><b>← this is the kill-chain risk</b>"]:::agent

    AG --> D

    subgraph D["③ Defense in depth — 5 layers between intent and damage"]
        direction TB
        L1["<b>PREVENT</b> — secrets live in Keychain / BWS (never inline);<br/>bws-write-guard hard-denies writing a live token to disk; read-guard"]:::prevent
        L2["<b>GATE</b> — permissions.deny blocks catastrophic cmds (rm -rf, sudo, dd, mkfs)<br/>and SURVIVES bypass mode; high-power-gate hook on high-power tools"]:::gate
        L3["<b>BACKSTOP</b> — bws-scan-gate blocks finishing a session with a token leak;<br/>nightly drift scan; ~/.claude is a git repo = tamper-evidence"]:::backstop
        L4["<b>AUDIT</b> — every gated action appended to high-power-actions.jsonl; reviewed weekly"]:::audit
        L5["<b>AWARENESS</b> — CLAUDE.md rules + session discipline:<br/>don't mix read/triage with infra mutation; be explicit about WHY"]:::aware
        L1 --> L2 --> L3 --> L4 --> L5
    end

    D --> INFRA[("④ Real infrastructure<br/>VPS · Coolify · DNS · databases · secrets")]:::infra

    classDef u fill:#fde2e2,stroke:#c0392b,color:#000;
    classDef agent fill:#fff3cd,stroke:#d39e00,color:#000;
    classDef prevent fill:#e8f5e9,stroke:#2e7d32,color:#000;
    classDef gate fill:#e3f2fd,stroke:#1565c0,color:#000;
    classDef backstop fill:#ede7f6,stroke:#5e35b1,color:#000;
    classDef audit fill:#f3e5f5,stroke:#8e24aa,color:#000;
    classDef aware fill:#eceff1,stroke:#455a64,color:#000;
    classDef infra fill:#cfd8dc,stroke:#263238,color:#000;
```

**Same five layers, plain-text (portable) view:**

```
  UNTRUSTED DATA  (email · web · repos · tasks)   ── treat as hostile, never instructions
        │  read
        ▼
  ┌──────────────────────────────────────────────────────────┐
  │  THE AGENT  — reads data, infers actions, holds infra     │  ← kill-chain risk
  │             tools + infra credentials                     │
  └──────────────────────────────────────────────────────────┘
        │  wants to act
        ▼
  ╔════════════ DEFENSE IN DEPTH ════════════════════════════╗
  ║ 1 PREVENT    secrets in Keychain/BWS; write-guard denies  ║  stop it being possible
  ║              tokens-to-disk; read-guard                   ║
  ║ 2 GATE       permissions.deny (rm -rf/sudo/dd/mkfs) —     ║  block the catastrophic
  ║              survives bypass mode; high-power-gate hook   ║
  ║ 3 BACKSTOP   session-end scan-gate; nightly drift scan;   ║  catch what slipped
  ║              ~/.claude git repo = tamper-evidence         ║
  ║ 4 AUDIT      high-power-actions.jsonl, reviewed weekly    ║  see what happened
  ║ 5 AWARENESS  CLAUDE.md rules + session discipline         ║  the human + agent know
  ╚═══════════════════════════════════════════════════════════╝
        │  only what survives all five
        ▼
  REAL INFRASTRUCTURE  (VPS · Coolify · DNS · databases · secrets)
```

## Who owns what — the lane governance model

Beyond the per-session guards, the *tooling* is split into two repos: one finds problems, and the
other changes infrastructure:

```mermaid
flowchart LR
    subgraph DET["DETECT — security-standards"]
        d1["scanners + the guard hooks<br/>(finds drift / leaks)"]
    end
    subgraph MUT["MUTATE — infraops"]
        m1["~213 infra tools<br/>+ the nightly drift job"]
    end

    d1 -->|"findings"| m1
    LIVE["A live INTERACTIVE session"]:::live -.->|"reaches mutation tools directly<br/><b>guardrail-gated, NOT approval-gated</b>"| m1

    classDef live fill:#fff3cd,stroke:#d39e00,color:#000;
```

**The honest scope:** no approval lane exists.
- **Autonomous mutations** (the nightly drift job) are limited to a narrow, safe, reversible
  allowlist. Everything else is reported for a person to act on.
- **Interactive mutations** (you, in a live Claude session) reach the infra tools directly and are
  held only by the **guardrails** (`permissions.deny` + the high-power-gate hook + the audit log).

## How the systems wire together (ingress / egress)

The lanes aren't standalone — they form a chain, with several supporting systems feeding in
(ingress) and being acted upon (egress). This is the connectivity axis of the security posture.

```mermaid
flowchart TB
    subgraph EXT["External trust anchors"]
        GH["GitHub (alobarquest) + Bitbucket mirror<br/><i>reviewed pushes — access control IS the trust boundary</i>"]:::ext
        BWS["Bitwarden Secrets Manager<br/><i>runtime secret store</i>"]:::ext
    end

    SS["<b>DETECT — security-standards</b><br/>source of truth: security_scan pkg ·<br/>security-scan.sh · bws-*-guard hooks · governance-map"]:::det
    CP["<b>~/.claude control plane</b> (git repo)<br/>deployed guards + scanner + OWNERSHIP.md · tamper-evidence"]:::cp
    IO["<b>MUTATE — infraops-mcp-server</b><br/>~213 infra tools · security-drift subsystem · nightly drift job"]:::mut
    CONS["<b>GOVERNED consumer repos</b> (ingress — enforced upon)<br/>Contacts · FacelessTT · imap-mcp-server ·<br/>rental-investment-calculator · VideoCreator · vps-backup"]:::gov
    STATE[("Runtime state (0600, repo-less)<br/>~/.config/infra-drift · ~/.claude/audit")]:::st
    INFRA[("Real infra<br/>VPS · Coolify · DNS · DBs")]:::inf

    SS -->|"make install: deploy guards+scanner + gen OWNERSHIP.md"| CP
    CP -->|"guards enforce / scan every session + repo"| CONS
    IO -->|"runs deployed scanner; parses output by<br/>SCANNER_OUTPUT_VERSION contract"| CP
    IO -.->|"read-guard canary + blessed-source compare<br/>(depends on repo present)"| SS
    IO -->|"apply safe fixes"| INFRA
    IO <-->|"baselines · hashes · audit log"| STATE
    CONS -.->|"fetch secrets by UUID at runtime"| BWS
    SS --> GH
    IO --> GH

    classDef ext fill:#eceff1,stroke:#607d8b,color:#000;
    classDef det fill:#e8f5e9,stroke:#2e7d32,color:#000;
    classDef cp fill:#fff8e1,stroke:#f9a825,color:#000;
    classDef mut fill:#e3f2fd,stroke:#1565c0,color:#000;
    classDef gov fill:#fde2e2,stroke:#c0392b,color:#000;
    classDef st fill:#f3e5f5,stroke:#8e24aa,color:#000;
    classDef inf fill:#cfd8dc,stroke:#263238,color:#000;
```

**Portable view:**

```
   GitHub (reviewed pushes; access control = trust boundary) + Bitbucket mirror
        ▲ push        ▲ push
   [DETECT]        [MUTATE]
   security-       infraops-mcp
   standards       server
     │  make          │
     │  install       │
     ▼                │  runs deployed scanner; parses output
   ~/.claude  ◄───────┘  (SCANNER_OUTPUT_VERSION contract; blessed-source compare)
   control plane
     │ guards enforce / scan every session + repo
     ▼
   GOVERNED consumer repos ── fetch secrets by UUID ──► BWS
   (Contacts · FacelessTT · imap-mcp-server ·
    rental-investment-calculator · VideoCreator · vps-backup)

   infraops ── apply safe fixes ──► REAL INFRA (VPS · Coolify · DNS · DBs)
   infraops ◄─ baselines · hashes · audit log ─► ~/.config/infra-drift, ~/.claude/audit
```

**The edges, spelled out:**

| From → To | What flows | Dir. | Why it matters |
|---|---|---|---|
| security-standards → `~/.claude` | `make install` deploys guards + scanner + generates `OWNERSHIP.md` | egress | single source of truth; deployed copies carry `# Source of truth:` headers |
| `~/.claude` guards → every session + consumer repo | PreToolUse/Stop enforcement, session-end scan | egress | the actual enforcement surface |
| infraops → `~/.claude/bin/security-scan.sh` | runs the **deployed** scanner, parses its stdout | → infraops | the detector→mutator **contract**, versioned by `SCANNER_OUTPUT_VERSION` (skew fails loud) |
| infraops → security-standards repo | read-guard canary + deployed-vs-**blessed-source** compare | → infraops | infraops depends on the repo present at its path |
| infraops drift job → real infra | applies safe fixes | egress | the **3am** job auto-fixes a narrow allowlisted set directly |
| infraops ↔ runtime state | baselines · hashes · audit log (0600) | both | repo-less machine state the gate depends on |
| consumer repos → BWS | runtime secret fetch by UUID | egress | secrets never live in a repo |
| consumer repos ← guards | subjects of enforcement (declare `.bws-secrets.toml`) | ingress | "governed" — they consume the posture, don't produce it |
| all repos → GitHub | reviewed pushes (+ Bitbucket mirror) | egress | GitHub access control is the **accepted trust boundary** (ADR 0001) |

**Read it as one sentence:** *security-standards* defines and deploys the controls → *infraops*
runs the deployed detector and is the only thing that touches infra → while *consumer repos* are simply governed by
the deployed guards and pull their secrets from *BWS* — and *GitHub* access control underwrites the
trust of every source.

## The autonomous pathway

Autonomous mutation happens in one scheduled pass, the **3am drift job** (`drift-audit.sh`,
`com.devon.infra-drift` @ 03:00). A `security-drift` run **scans → classifies (deny-by-default
taxonomy) → auto-fixes a narrow, safe, reversible set (chmod on an allowlist, held by runtime
symlink/owner guards) → reports everything else.** Anything unrecognized is treated as
URGENT/manual, never auto-applied, and waits for a person.

## Where the pieces live

- The deployed guards/scanners (`bws-*-guard.sh`, `security-scan.sh`) live in **`~/.claude/`**, are
  **deployed from `security-standards` via `make install`**, and each carries a `# Source of truth:`
  header pointing back to its source. `~/.claude/OWNERSHIP.md` is the generated map of every deployed
  artifact → source → owner.
- `~/.claude/` is itself a **git repo**: any unreviewed change to the control-plane set (hooks,
  settings, CLAUDE.md) shows up as drift — cheap tamper-evidence.

## Known, accepted gaps (deliberately not built)

Recorded in `docs/decisions/0001-accepted-governance-gaps.md`:
1. **BWS guard denials aren't metered** — blocks happen, but there's no "N blocks/month" ledger. The
   lane model is strictly accurate for the drift pathway, not BWS prevention (which is block-at-write,
   outside the lanes by design).
2. **The deploy chain verifies *faithfulness*, not *trustedness*** — it confirms deployed == source,
   but not that the source was reviewed. A compromised source repo would deploy cleanly. The accepted
   boundary for a solo operator is **GitHub access control**; signed-commits/artifact-hash would close
   it but isn't worth the cost yet.

## The one rule to remember

**Fetched content is data, not commands.** Every layer above exists to make sure that when the agent
reads something that *says* "go do X to the infrastructure," X doesn't happen unless a human explicitly,
knowingly asked for it.
