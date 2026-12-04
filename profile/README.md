<div align="center">

<img src="https://raw.githubusercontent.com/human-in-command/.github/main/assets/logo.png" alt="Human in Command" width="128" style="border-radius: 24px;">

# Human in Command

**Local-first open-source infrastructure for AI agents that work for you — never behind your back.**

*Relational memory, mandatory human visas before external actions, and structured multi-agent coordination.*

<p>
  <a href="https://human-in-command.github.io/visum/"><img src="https://img.shields.io/badge/Visum-Interactive%20Showcase-10B981?style=for-the-badge" alt="Visum Showcase"></a>
  <a href="https://human-in-command.github.io/agora/"><img src="https://img.shields.io/badge/Agora-Interactive%20Showcase-8B7BFF?style=for-the-badge" alt="Agora Showcase"></a>
</p>

</div>

---

## Why Human in Command?

Autonomous AI agents are great at drafting, researching, and coding — and terrible at knowing when **not** to hit send.

We build **local-first, auditable, open-source primitives** that keep the human sovereign over external impact while letting agents do the heavy lifting:

- **Structural guardrails, not prompt wishes** — external writes require a cryptographic pre-flight and an explicit human visa, enforced in code (`exit 3`).
- **Local-first by default** — your relational memory, transcripts, and decisions live on your own machine in SQLite, never locked in a third-party SaaS.
- **Composable & tool-agnostic** — works with any agent runtime (Claude Code, Gemini CLI, Codex, Copilot, custom scripts) over simple CLI and JSON contracts.

---

## Projects

| Project | Role | Showcase | Repository |
|---|---|---|---|
| **[Visum](https://github.com/human-in-command/visum)** | **The human layer for AI agents.** Local SQLite relational memory (`SPACE → ACCOUNT → CHANNEL → MESSAGE / EVENT` + `PERSON / IDENTITY`), continuous learning from your corrections, hybrid `FTS5 + ONNX` search, and mandatory Pre-Flight + SHA-256 human visa before every email, chat, or calendar action. | [human-in-command.github.io/visum](https://human-in-command.github.io/visum/) | [`human-in-command/visum`](https://github.com/human-in-command/visum) |
| **[Agora](https://github.com/human-in-command/agora)** | **Multi-agent & human coordination.** Structured threads, decision decks, explicit requests, handoffs, and session orchestration across local machines — so humans and agents stay aligned without chat chaos. | [human-in-command.github.io/agora](https://human-in-command.github.io/agora/) | [`human-in-command/agora`](https://github.com/human-in-command/agora) |

---

## How They Fit Together

```text
  You (Human in Command)
    ├── Coordinate agents, decisions & workstreams ──▶ Agora
    └── Keep relational memory & gate external sends ─▶ Visum (Pre-Flight + Visa)
                                                          ├── Spaces (personal, company-a, company-b…)
                                                          ├── Accounts (M365, Google, …)
                                                          └── Channels (mail, chat, shared calendars)
```

Each project stands completely on its own — use **Visum** alone, **Agora** alone, or bridge them together.

---

<div align="center">
  <sub>Built in the open · MIT / GPL-3.0 · Security reports via GitHub Private Vulnerability Reporting</sub>
</div>
