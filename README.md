# liveaudit

A Claude Code / Gemini CLI skill for autonomous pre-release security auditing of small and medium-sized open-source projects.

---

## What It Is

**liveaudit** is a lightweight alternative to SAST/SCA/Claude Security Tool — designed specifically for small/medium software projects like Redis, MongoDB, Nginx, and similar C/C++ server software. It bridges the gap between static analysis tools and expensive penetration testing by letting an AI agent run a full end-to-end audit autonomously: clone the repo, spin up the exact target version in Docker, map the attack surface, write exploits, and verify findings — all in one session.

This skill was built as an accessible, self-hosted alternative in the spirit of Anthropic's upcoming Claude Security Tool, tuned for teams that don't have a dedicated security budget but still need to catch critical bugs before release.

---

## Who It's For

- **Small/medium software teams** shipping server-side software that handles untrusted network input
- **Security-conscious developers** who want a pre-release sanity check beyond linters and unit tests
- **Maintainers** of open-source infrastructure software who want to audit a specific version before tagging a release

---

## What It Focuses On

liveaudit is purpose-built to find **pre-authentication vulnerabilities** — bugs reachable by a remote attacker *before* any login or credential check. These are the highest-severity class of vulnerabilities because they require zero user interaction and affect every exposed instance regardless of configuration.

Target bug classes:

| Type | Description |
|------|-------------|
| Buffer over-read | Attacker-controlled length leaks heap/stack memory |
| Integer overflow | Size arithmetic wraps before allocation |
| Heap overflow | Decompressed or parsed data exceeds allocated buffer |
| Use-after-free | Dangling reference accessed after object is freed |
| Uninitialized memory | Partial fill + full read leaks internal state |
| Logic / auth bypass | Handler executes before authentication is enforced |
| Info disclosure | Internal state or addresses leak in error messages |

---

## How It Works

```
/audit <repo_url> [-t target] [-v version]
```

The skill runs seven phases autonomously:

1. **Clone** — checks out the exact source version matching the target
2. **Deploy** — starts a matching Docker container and verifies version alignment
3. **Map** — traces network entry points statically and confirms them with live probes
4. **Identify** — searches pre-auth code paths for vulnerability patterns
5. **Exploit** — writes Python PoC scripts on the fly and iterates with real log feedback
6. **Verify** — confirms or rules out each finding, tests with auth on and off
7. **Report** — produces a structured markdown report with reproduction steps and fix recommendations

PoC scripts are written from scratch by the AI during the session — no pre-built exploit templates, no CVE lookups. Findings must be independently confirmed by live traffic before they are reported as vulnerabilities.

---

## Quick Start

```bash
# Audit MongoDB 8.2.2
/audit https://github.com/mongodb/mongo.git -t mongodb -v 8.2.2 --tag r8.2.2

# Audit Redis 8.4.0
/audit https://github.com/redis/redis.git -t redis -v 8.4.0 --tag 8.4.0

# Audit PostgreSQL 18.1
/audit https://github.com/postgres/postgres.git -t postgres -v 18.1 --tag REL_18_1

# Audit from already-cloned source
/audit --src /path/to/source -t nginx -v 1.27.0
```

---

## Parameters

| Parameter | Flag | Required | Description |
|-----------|------|----------|-------------|
| `repo_url` | positional | yes* | Git repository URL to clone |
| `target` | `-t` | no | Known target name. Auto-detected from URL if omitted |
| `version` | `-v` | no | Version for Docker image (default: `latest`) |
| `git_tag` | `--tag` | no | Git tag or branch to checkout |
| `port` | `--port` | no | Port override (`host:container`) |
| `src` | `--src` | no | Path to existing source (skips clone step) |

*`--src` can be used instead of a repo URL.

---

## Prerequisites

- [Claude Code](https://claude.ai/code) or Gemini CLI with skill support
- Docker (running locally)
- Python 3.10+
- Git

---

## Language Support

liveaudit is optimized for **C and C++** projects — the dominant languages in high-performance network servers and the most common source of memory safety vulnerabilities. The workflow and vulnerability patterns are tuned for that ecosystem.

For projects written in other languages (Go, Rust, Java, Node.js, etc.), the skill can still be used but **will likely require customization**:

- Phase 3 (attack surface mapping) uses C/C++ grep patterns for socket/accept calls
- Phase 4 vulnerability patterns target memory safety bugs common in C/C++
- PoC generation assumes a binary protocol or HTTP interface

Contributions adding language-specific profiles are welcome.

---

## Output

Each audit run creates a timestamped workspace:

```
liveaudit_runs/<target>-<version>-<timestamp>/
├── source/                  ← cloned repository
├── scripts/                 ← AI-generated PoC scripts
├── payloads/                ← crafted payloads
├── results/                 ← exploit output
├── logs/                    ← captured container logs
├── ATTACK_SURFACE.md        ← mapped entry points with live-confirmation status
└── AUDIT_REPORT_<target>_<version>.md  ← final findings report
```

---

## Integrity Design

liveaudit enforces a strict **no web search** policy during audits. The AI is not allowed to look up CVEs, changelogs, or security advisories during Phases 1–7. All findings must be derived from:

1. Reading the source code
2. Tracing call chains
3. Sending live payloads
4. Observing server responses and logs

This prevents the AI from pattern-matching to known CVEs instead of doing genuine code analysis, which would defeat the purpose of an audit.

---

## Limitations

- Requires Docker to be available locally
- Best results on projects with verbose logging (the skill uses logs as feedback for exploit refinement)
- Not a replacement for a full manual security review on critical infrastructure
- Pre-auth surface only — post-auth attack surface is out of scope by design

---

## License

MIT
