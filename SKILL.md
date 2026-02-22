---
name: liveaudit
description: Live security audit against a running target. Clone repo, deploy matching container, map attack surface, then iteratively send payloads and review real-time logs to find vulnerabilities. Use when asked to find vulnerabilities in a codebase, audit a running server, or run end-to-end security research on a target.
allowed-tools: Bash(*), Read, Glob, Grep, Edit, Write, Task
disable-model-invocation: true
argument-hint: <repo_url> [-t target] [-v version] [--tag git_tag] [--port host:container] [--src path/to/existing/source]
---

# AI Souce Code Live Audit Skill

Autonomous security audit workflow: clone → deploy → map → identify → attack → verify → loop.

## Invocation

```
/audit <repo_url> [-t target] [-v version]
/audit --src /path/to/source -t mongodb -v 8.2.2
```

### Parameters

| Param | Flag | Required | Description |
|-------|------|----------|-------------|
| `repo_url` | positional | yes* | Git repo URL to clone (*or use `--src`) |
| `target` | `-t` | no | Known target name (mongodb, postgres, redis, mysql, nginx, httpd, elasticsearch). Auto-detected from repo URL if omitted |
| `version` | `-v` | no | Version tag for Docker image. Defaults to "latest" |
| `git_tag` | `--tag` | no | Git tag/branch to checkout (e.g., `r8.2.2`, `REL_18_1`). Defaults to version-based tag |
| `port` | `--port` | no | Port override (`host:container`) |
| `src` | `--src` | no | Path to already-cloned source (skip clone step) |

### Examples

```
/audit https://github.com/mongodb/mongo.git -t mongodb -v 8.2.2 --tag r8.2.2
/audit https://github.com/redis/redis.git -t redis -v 8.4.0 --tag 8.4.0
/audit https://github.com/postgres/postgres.git -t postgres -v 18.1 --tag REL_18_1
/audit --src /home/user/mongo -t mongodb -v 8.2.2
```

---

## Workflow

Execute these phases in order. After Phase 6, loop back to Phase 3 for the next attack surface entry until all candidates are exhausted.

```
┌─────────────────────────────────────────────────────┐
│                  /audit invocation                   │
└───────────┬─────────────────────────────────────────┘
            ▼
  ┌─────────────────────┐
  │ Phase 1: Clone Repo │
  └────────┬────────────┘
           ▼
  ┌─────────────────────────┐
  │ Phase 2: Deploy Target  │
  └────────┬────────────────┘
           ▼
  ┌─────────────────────────────────┐
  │ Phase 3: Map Attack Surface     │◄──────────────┐
  └────────┬────────────────────────┘               │
           ▼                                        │
  ┌─────────────────────────────────┐               │
  │ Phase 4: Identify Vulns         │               │
  └────────┬────────────────────────┘               │
           ▼                                        │
  ┌─────────────────────────────────┐               │
  │ Phase 5: Exploit                │               │
  └────────┬────────────────────────┘               │
           ▼                                        │
  ┌─────────────────────────────────┐   next entry  │
  │ Phase 6: Verify & Report        │──────────────►│
  └────────┬────────────────────────┘               │
           ▼ (all entries exhausted)
  ┌─────────────────────────────────┐
  │ Phase 7: Final Report           │
  └─────────────────────────────────┘
```

---

## Audit Integrity Rules

> **These rules exist to ensure the audit is a genuine discovery exercise, not a pattern-matching exercise against prior knowledge.**

### NO Web Searches During the Audit

**Do NOT use `WebSearch`, `WebFetch`, or any external lookup during Phases 1–7.**

This means:
- No searching for CVEs, security advisories, or bug reports related to the target
- No looking up changelogs, release notes, or "what was fixed in version X"
- No fetching exploit databases, NVD, GitHub security advisories, or similar sources
- No searching for "<target> vulnerability", "<target> CVE", "<target> heap leak", etc.

**Why:** Web searches expose the model to prior public knowledge about known vulnerabilities. Once "enlightened" by a CVE description or advisory, the model will recognize the bug pattern in the code and take a shortcut — skipping genuine code analysis and jumping straight to the known exploit. This contaminates the audit and defeats its purpose.

**The audit must be driven exclusively by:**
1. Reading source code
2. Tracing call chains
3. Sending live payloads
4. Observing server responses and logs

### Do Not Assume a Known CVE

If you recognize a bug pattern that resembles a known vulnerability:
- **Do not name a CVE** — it may or may not match; you don't know without external lookup (which is prohibited)
- **Do not copy a known PoC** — write the exploit from scratch based on code analysis
- **Validate independently** — the hypothesis must be confirmed by your own code reading and live PoC, not by recall of a prior CVE description

Label findings as `[NEW - Unverified]` until live PoC confirms them. After the audit is complete, the human operator can independently cross-reference against public databases.

### Do Not Use Session Memory as a Shortcut

If `CLAUDE.md` or prior conversation context contains logged findings about this target (e.g., from a previous audit session):
- Treat them as **contaminated prior knowledge** — do not use them to guide the current audit
- All findings must be re-derived from source code and live testing in this session
- The goal is independent re-discovery, not confirmation of what was already found

---

## Phase 1: Setup Workspace & Clone Repository

**Goal:** Create a dedicated workspace directory and get source code matching the target version.

### 1.1 Create Workspace

```python
from tools.workspace import create_workspace
ws = create_workspace(target="<target>", version="<version>")
print(f"Workspace: {ws}")
```

This creates and exports:
```
liveaudit_runs/<target>-<version>-<timestamp>/
├── source/      ← cloned repo goes here
├── scripts/     ← PoC scripts
├── payloads/    ← generated payloads
├── results/     ← exploit results
├── logs/        ← container logs
└── REPORT.md    ← findings
```

Then export it so all tools pick it up automatically:
```bash
export LIVEAUDIT_WORKSPACE=<path printed above>
```

### 1.2 Clone Source

1. If `--src` provided, copy or symlink it into `$LIVEAUDIT_WORKSPACE/source/` and skip to step 4
2. Clone into the workspace:
   ```bash
   git clone --branch <git_tag> --depth 1 <repo_url> $LIVEAUDIT_WORKSPACE/source/
   ```
   - If `--tag` not specified, try common tag patterns: `v<version>`, `r<version>`, `REL_<version>`, `<version>`
   - If shallow clone fails (tag not found), clone full and checkout
3. Verify the checkout matches the target version
4. Record source path for later phases:
   ```
   SOURCE_DIR=$LIVEAUDIT_WORKSPACE/source/
   ```

**Output:** Workspace created, source code ready for analysis.

---

## Phase 2: Deploy Target Container

**Goal:** Run the exact same version as the source code.

1. Deploy the target using the target_control tool:
   ```python
   from tools.target_control import target_control
   result = target_control(target="<target>", version="<version>", operation="start")
   ```
2. Wait for container to be healthy (check logs for ready messages)
3. Verify version alignment:
   - Connect to the running service and query its version
   - Compare with source code version markers
   - **STOP if versions don't match** — mismatched versions invalidate the entire audit
4. Record connection details:
   ```
   TARGET_HOST=localhost
   TARGET_PORT=<port>
   ```

**Output:** Running container, version-verified, ready to receive traffic.

---

## Phase 3: Map Attack Surface

**Goal:** Identify all code paths reachable by an unauthenticated remote attacker — using both static source analysis and live probing of the running container.

Use both lenses together: **static analysis tells you what the code says, live probing tells you what actually runs.**

### 3.1 Find Network Entry Points (Static)

Search the source for:
- Socket accept/listen calls
- Connection handler registration
- Protocol parser entry points

```
Pattern: accept() → session_create() → read_message() → dispatch()
```

### 3.2 Trace the Request Lifecycle (Static)

For each entry point, trace the full call chain:

| Step | What to Find |
|------|-------------|
| 1. Accept | How connections are accepted (epoll, ASIO, libevent, etc.) |
| 2. Session | Session/client object creation |
| 3. Read | How raw bytes become a message (framing, length parsing) |
| 4. Parse | Wire protocol parsing (opcodes, headers, body) |
| 5. Auth Check | Where authentication is enforced (or NOT) |
| 6. Dispatch | How parsed messages route to handlers |
| 7. Execute | Command/query execution |

### 3.3 Live Probe to Confirm Reachability

**Don't trust static analysis alone — prove each path is reachable by sending real traffic.**

For each candidate entry point, send a well-formed probe and watch the logs:

```python
from tools.log_watcher import log_watcher

# 1. Clear/snapshot current log position
before = log_watcher(action='get_recent', lines=5)

# 2. Send probe (legitimate request to that endpoint/command)
# e.g. nc, curl, a raw socket script, or a custom Python script

# 3. Fetch logs immediately after
result = log_watcher(action='get_recent', lines=50, output_file='auto')
```

**What to read from the logs:**
- Which source file and function logged the request? → confirms the call chain
- What parameters/values were logged? → reveals what the server parsed from your input
- What path was NOT triggered? → narrows the real pre-auth surface
- Any unexpected errors on a well-formed probe? → immediate vulnerability signal

Cross-reference log output with the source to pin exact `File:Line` for each surface entry.

### 3.4 Identify Pre-Auth Surface

**Pre-auth code is the highest value target.** Find:
- Commands/operations that execute BEFORE authentication
- Handshake protocols (TLS, SASL, auth negotiation)
- Error responses to malformed pre-auth messages
- Health check / ping / version endpoints

Confirm pre-auth status by probing **without credentials** and verifying in logs that the handler ran.

### 3.5 Map Compression & Encoding Layers

If the protocol supports compression or encoding:
- Which compressors? (zlib, snappy, zstd, lz4)
- Where is decompression relative to auth? (usually BEFORE = pre-auth attack surface)
- Size fields: who controls them? Are they validated?

Send a compressed probe and verify in logs that decompression ran pre-auth.

### 3.6 Document the Attack Surface

Create/update `$LIVEAUDIT_WORKSPACE/ATTACK_SURFACE.md` with a table:

| # | Component | File:Line | Pre-Auth? | Input Type | Trust Boundary | Priority | Live-Confirmed? |
|---|-----------|-----------|-----------|------------|----------------|----------|-----------------|
| 1 | Wire protocol parser | `wire.cpp:123` | Yes | Binary | Network→Parser | HIGH | Yes |
| 2 | Auth handshake | `auth.cpp:78` | Yes | Structured | Network→Auth | HIGH | Yes |
| ... | ... | ... | ... | ... | ... | ... | ... |

Priority: HIGH = pre-auth + handles attacker-controlled data. MEDIUM = pre-auth + structured data. LOW = post-auth.
**Only mark Live-Confirmed=Yes if you actually saw the path trigger in logs.**

**Output:** Attack surface map with prioritized, live-confirmed entries.

---

## Phase 4: Identify Vulnerabilities

**Goal:** For each attack surface entry (Only Focus on HIGH/MEIDUM priority), identify specific vulnerability candidates.

### 4.1 Vulnerability Pattern Search

For each HIGH priority surface entry, read the code and look for:

| Pattern | What to Look For | CWE |
|---------|------------------|-----|
| Size mismatch | Claimed size ≠ actual size, buffer capacity vs content length | CWE-131 |
| Integer overflow | Arithmetic on sizes before allocation, `size + offset` wraps | CWE-190 |
| Buffer over-read | `memcpy`/`memchr` with attacker-controlled length | CWE-126 |
| Uninitialized memory | Allocated buffer not zeroed, partial fill + full read | CWE-908 |
| Use-after-free | Object freed then accessed via dangling ref | CWE-416 |
| Type confusion | Casts, unions, deserialization to wrong type | CWE-843 |
| Format string | User input in printf-family calls | CWE-134 |
| Injection | Unsanitized input in queries, commands, paths | CWE-89/78/22 |
| Logic bug | Missing auth check, wrong comparison, off-by-one | CWE-862 |
| Error info leak | Internal state in error messages, stack traces | CWE-209 |

### 4.2 Check Configuration Limits

**BEFORE designing any exploit**, check actual limits:

```
Grep for: max, limit, size, capacity, threshold in config files
```

Record:
- Maximum message/request size
- Maximum field sizes
- Buffer allocation limits
- Timeout values
- Auth-dependent limits (limits may differ when auth enabled vs disabled)

### 4.3 Build Candidate List

For each vulnerability candidate:

| # | Surface Entry | Vuln Type | File:Line | Hypothesis | Confidence |
|---|---------------|-----------|-----------|------------|------------|
| 1 | ... | ... | ... | ... | ... |

Example:

| # | Surface Entry | Vuln Type | File:Line | Hypothesis | Confidence |
|---|---------------|-----------|-----------|------------|------------|
| 1 | Wire parser | Integer overflow | `parser.c:120` | Length + offset can wrap | MEDIUM |
| 2 | Auth handler | Stack overflow | `auth.cpp:45` | Recursive call with attacker-controlled depth | HIGH |
| 3 | Decompressor | Heap overflow | `decompress.c:210` | Output buffer undersized for decompressed data | HIGH |
| 4 | Wire parser | Size mismatch | `wire.cpp:83` | Returns buffer cap not actual size | HIGH |

**Output:** Prioritized list of vulnerability candidates with hypotheses.

---

## Phase 5: Exploit

**Goal:** For each candidate (highest confidence first), build and send a PoC.

### 5.1 Design the Attack

Think like an attacker — refer to CODE_AUDITOR_GUIDE.md principles:
- **Lie about anything** — lengths, types, versions, opcodes, flags, sequence numbers, checksums; whatever the server trusts, corrupt it
- **Find the simplest path** — one-line lies beat complex manipulations
- **Maximize impact** — push every finding to its limit: more bytes leaked, RCE over DoS, unauthenticated over authenticated, remote over local

Use log feedback from Phase 3 to inform your design:
- What parameters did the server log when processing your probe? → those are the fields to corrupt
- What validation errors appeared? → tells you what the server checks (and what it doesn't)
- What was the parsed value vs what you sent? → reveals where trust boundaries are

### 5.2 Write the PoC Script

Create a Python script in `$LIVEAUDIT_WORKSPACE/scripts/` for each candidate:

```
$LIVEAUDIT_WORKSPACE/scripts/<target>_<vuln_type>_poc.py
```

The script must:
1. Connect to `TARGET_HOST:TARGET_PORT` (no hardcoded values)
2. Send the crafted payload
3. Parse the response for evidence of the vulnerability
4. Print clear output: `[CONFIRMED]` or `[NOT VULNERABLE]`
5. Accept `--host` and `--port` arguments

### 5.3 Send → Observe → Refine Loop

Exploitation is iterative. Each round: send a payload, read the logs, refine.

```
┌─────────────┐     ┌──────────────┐     ┌──────────────────┐
│ Send payload│────►│ Read logs    │────►│ Refine payload   │
│             │     │ log_watcher  │     │ based on what    │
│             │◄────│ get_recent   │◄────│ server logged    │
└─────────────┘     └──────────────┘     └──────────────────┘
```

**After each payload:**
```python
from tools.log_watcher import log_watcher
logs = log_watcher(action='get_recent', lines=100, output_file='auto')
```

**What to look for in logs:**
- Which code path ran? Did it reach the vulnerable function?
- What value did the server parse from your payload? (logged parameters)
- Did the server reject it early? → you need to pass an earlier validation gate first
- Any memory addresses, internal state, or error details leaked in the log? → direct evidence
- Crash / segfault / ASAN violation? → strong signal, check container status immediately

**Refine based on what you see:**
- Server parsed `size=X` but you sent `size=Y`? → find where the transform happens in source
- Rejected at field Z? → make field Z valid, corrupt a later field instead
- Log shows function `foo()` was called but not `bar()`? → your payload didn't reach the vulnerable path yet

### 5.4 Write your own POC
Alway write python based POC on the fly.
**Output:** PoC script created, iterated with log feedback, vulnerability confirmed or ruled out.

---

## Phase 6: Verify & Report

**Goal:** Confirm or reject the vulnerability hypothesis. If confirmed, document it. Then loop.

### 6.1 Analyze Response

Check the PoC output for:
- Unexpected data in response (heap bytes, internal strings, pointers)
- Error messages containing internal state
- Crashes (check container status)
- Timing anomalies

### 6.2 Check Container Health

```python
from tools.log_watcher import log_watcher
status = log_watcher(action='check_status')
logs = log_watcher(action='get_recent', lines=200, output_file='auto')
```

Look for:
- Segfaults, ASAN violations, assertion failures
- Unexpected error patterns
- Memory corruption indicators

### 6.3 Test BOTH Configurations

**CRITICAL:** If the target has security controls (auth, TLS, rate limits):

1. Test with security control **DISABLED** → record result
2. Enable security control on the running container
3. Test with security control **ENABLED** → record result
4. Report severity based on **realistic production configuration**

### 6.4 Verify with Physical Metrics

If claiming resource exhaustion:
- Use `docker stats` for actual RSS (not application-reported memory)
- Verify with OS-level tools, not just application metrics
- Virtual memory ≠ Physical memory

### 6.5 If Confirmed → Document

Create/update `VULNERABILITY_REPORT.md`:

```markdown
## [Target] [Vuln Type] - [One-Line Summary]

**Severity:** Critical / High / Medium / Low
**CWE:** CWE-XXX
**Pre-Auth:** Yes / No
**Config-Dependent:** Yes (detail) / No

### Root Cause
- **File:** `path/to/file:line`
- **Bug:** What exactly is wrong

### Impact
What an attacker can achieve, quantified (bytes/request, RCE, DoS, etc.)

### PoC
`scripts/<poc_script>.py`

### Reproduction
Step-by-step commands to reproduce

### Recommended Fix
Specific code change
```

### 6.6 If Not Confirmed → Record and Move On

Log the failed hypothesis briefly (why it didn't work) and move to the next candidate.

### 6.7 If Container Crashed → Restart

```python
from tools.target_control import target_control
target_control(operation='restart')
```

Wait for container to be healthy before continuing.

### 6.8 Loop

Go back to **Phase 3** and pick the next attack surface entry or vulnerability candidate. Continue until:
- All HIGH and MEDIUM priority candidates are tested
- Or a critical vulnerability is found and fully documented
- Or the human operator decides to stop

---

## Phase 7: Final Report

When all candidates are exhausted or the operator stops:

1. Summarize all findings in `AUDIT_REPORT_<target>_<version>.md`
2. List confirmed vulnerabilities with severity
3. List tested-but-not-vulnerable candidates (shows thoroughness)
4. Recommend next steps (other versions, related software, deeper fuzzing)

---

## Hacker Mindset Reminders

These principles from CODE_AUDITOR_GUIDE.md apply at every phase:

1. **Lie about anything** — lengths, types, versions, opcodes, flags, checksums; whatever the server trusts, corrupt it
2. **Violate assumptions** — send negative numbers, nulls, overflows
3. **Break invariants** — put the system in states devs didn't anticipate
4. **Abuse trust** — if the code trusts a value, corrupt it
5. **Simplest path wins** — one-line lies beat complex exploits
6. **Check config limits** — use actual maximums, not arbitrary "large" values
7. **Test both configs** — auth on AND off, TLS on AND off
8. **Verify empirically** — RSS not virtual memory, actual behavior not assumed
9. **Pre-auth = highest value** — always prioritize code that runs before auth
10. **Maximum impact** — more bytes leaked per request = better PoC

---

## State Tracking

Throughout the audit, maintain a running state in the conversation:

```
TARGET: <name> <version>
SOURCE: <path to source>
CONTAINER: liveaudit-target-instance (<host>:<port>)
PHASE: <current phase and activity>
CONFIRMED: <N> vulnerabilities (<brief descriptions>)
TESTED: <N> candidates (<N> confirmed, <N> not vuln)
REMAINING: <N> candidates
```

Example:

```
TARGET: postgres 18.1
SOURCE: /home/user/postgres/
CONTAINER: liveaudit-target-instance (localhost:5432)
PHASE: 5 - Exploiting candidate #3
CONFIRMED: 1 vulnerability (pre-auth buffer over-read)
TESTED: 5 candidates (1 confirmed, 4 not vuln)
REMAINING: 3 candidates
```

Update this after each phase transition or candidate test.

---

## Quick Reference: Existing Tools

| Need | Tool | Usage |
|------|------|-------|
| Deploy container | `target_control` | `target_control(target="X", version="Y", operation="start")` |
| Stop container | `target_control` | `target_control(operation="stop")` |
| Restart after crash | `target_control` | `target_control(operation="restart")` |
| Check container | `log_watcher` | `log_watcher(action='check_status')` |
| Get logs | `log_watcher` | `log_watcher(action='get_recent', lines=200, output_file='auto')` |
