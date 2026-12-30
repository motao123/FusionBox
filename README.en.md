<div align="center">

<img src="docs/generated/logo.svg" alt="FusionBox terminal icon" width="92">

# FusionBox

**One command to take over an entire Linux server**

9 modules · 75-application market · 22 managed entries · 3486 bilingual keys · critical changes can be rolled back

[![version](https://img.shields.io/badge/version-1.75.0-blue)](https://github.com/motao123/FusionBox/releases)
[![CI](https://github.com/motao123/FusionBox/actions/workflows/release.yml/badge.svg)](https://github.com/motao123/FusionBox/actions/workflows/release.yml)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![platform](https://img.shields.io/badge/Linux-Debian%20%7C%20Ubuntu%20%7C%20CentOS%20%7C%20Alpine-orange)](#appendix)
[![GitHub release downloads](https://img.shields.io/endpoint?url=https%3A%2F%2Fmotao123.github.io%2FFusionBox%2Fgenerated%2Fgithub-downloads-shield.json)](https://github.com/motao123/FusionBox/releases)
[![GitHub Stars](https://img.shields.io/github/stars/motao123/FusionBox)](https://github.com/motao123/FusionBox/stargazers)
[![Docs](https://img.shields.io/badge/docs-online-2ea44f)](https://motao123.github.io/FusionBox/guide.html)
[![Discussions](https://img.shields.io/badge/discussions-open-1f883d)](https://github.com/motao123/FusionBox/discussions)

English | [简体中文](README.md) | [Docs](https://motao123.github.io/FusionBox/guide.html) | [Roadmap](ROADMAP.md) | [Releases](https://github.com/motao123/FusionBox/releases) | [Contributing](CONTRIBUTING.md)

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/motao123/FusionBox/main/install.sh)
```

<sub>Debian · Ubuntu · CentOS · RHEL · Fedora · Alpine | amd64 / arm64 | requires root | Mostly Bash, with controlled Python helpers</sub>

</div>

---

## Contents

| Learn | Use & Reference |
|---|---|
| [What Is FusionBox](#what-is-fusionbox) | [Capability Map](#capability-map) |
| [Key Features](#key-features) | [Managed Application Market](#managed-application-market) |
| [Demo](#demo) | [Quality & Verification](#quality--verification) |
| [Quick Start](#quick-start) | [Recent Changes](#recent-changes) |
| [Contributing](#contributing) | [Command Reference](#command-reference) |
| [Honest Boundaries](#honest-boundaries) | [Appendix](#appendix) |
| [Acknowledgements](#acknowledgements) | [License](#license) |

---

## What Is FusionBox

**FusionBox is an SSH-friendly Linux server operations toolkit for Debian / Ubuntu / CentOS / RHEL / Fedora / Alpine.** It brings system administration, network diagnostics, web deployment and certificates, Docker and managed applications, proxy, WARP, workspaces and cluster control into one command and one operating model that values backups, rollback and verifiability. Its goal is not to replace a web panel, but to be the workbench for running a server well from SSH.

It is built for individual developers, site owners and operations teams who want to stay in the terminal without giving up safety boundaries. Instead of pasting one-off commands, FusionBox turns risky actions into preflightable, confirmable, JSON-readable workflows and states which steps can be rolled back, which destructive actions are irreversible, and which verification tier each claim reached.

**Design trade-offs:**

- **Critical changes can be rolled back.** Changes are staged, backed up and verified before activation; failures roll back automatically, so machines are not left half-changed. Destructive actions such as full reinstall, cleanup or uninstall require explicit confirmation and state their irreversible scope.
- **A typo gets an explicit next step.** Unknown module subcommands print an actionable next step and exit with code 2 instead of silently opening a menu; an unknown top-level command exits with code 1. Use an interactive terminal when opening a module menu without arguments.
- **Managed applications are data-driven.** A declarative catalog plus built-in templates: digest-pinned images, localhost-only publishing, memory/CPU/PID limits, real health checks and disk preflight; the full install, update, backup, uninstall and reinstall lifecycle is testable.
- **Only configuration that is actually read is declared.** Every key in `config.yaml` maps to a real read path, so a changed switch cannot silently do nothing.
- **Verification claims are tiered.** Local mocks / isolated fixtures / real-machine tests / unverified are reported separately; no "should work" promises.

| Better suited for | Less suited for |
|---|---|
| Individuals, site owners and small teams comfortable with SSH and the command line who want a disciplined path from provisioning to long-term operations | Users who want every action to happen by clicking in a browser and do not want a CLI |
| VPS or dedicated-server scenarios needing rollback-capable updates, backup and restore, controlled app deployment and scriptable integration | Commercial hosting platforms needing multi-tenancy, billing and enterprise RBAC |
| Operations workflows that feed JSON, Prometheus, MCP or Webhook into automation | Applications that require Docker-socket admin panels, host networking or privileged containers |

> For the full trade-offs and currently unverified items, see [ROADMAP.md](ROADMAP.md) and [Honest Boundaries](#honest-boundaries).

---

## Key Features

- **Backup and restore loop**: `push-path` archives carry a manifest v2 with per-file SHA-256 and metadata; `cloud-backup verify` checks integrity and member safety; `restore --dry-run` rehearses before a safe restore into a new directory; Compose transactional restore, logical database dumps, system backups and Docker auto-update rollback are covered too.
- **Managed application lifecycle**: `market managed install/status/update/backup/uninstall` is data-driven with digest-pinned images, localhost-only publishing, resource limits, real health checks and disk preflight; multi-container apps support dependency order, image swaps and rollback.
- **Automation and notifications**: Docker auto-update, scheduled health checks, certificate and disk reminders, proxy quota enforcement, and cloud-backup scheduling all feed Webhook / Telegram; `system tasks` summarizes scheduled task state and log tails, while `system notify send` lets scripts send notifications manually.
- **Network, proxy and web**: Xray / v2ray / sing-box backends with VLESS / VMess / Trojan / Hysteria2 / TUIC / Shadowsocks; DDNS, Cloudflare Tunnel, benchmarks and unlock checks; LNMP / LAMP, SSL issuance and renewal, reverse proxy, L4 forwarding and site backups.
- **SSH-friendly and scriptable**: help is read-only; unknown module subcommands return a stable exit code 2 (unknown top-level commands return 1); `--json` covers major commands; bash completion reads modules live; bilingual zh_CN/en (3486 keys in parity); Prometheus metrics, read-only MCP and cluster health summary.
- **Honest verification and supply chain**: synchronized CI static gates, real-server and real-machine acceptance, four verification tiers; releases ship with SHA-256 checksums and a CycloneDX SBOM, and test assets are not included in packages.

---

## Demo

The images below are structural illustrations of real command output; actual values vary by machine.

<p align="center"><img src="docs/generated/demo-cli.svg" alt="FusionBox CLI doctor, backup push, update-check and alerts" width="720"></p>
<p align="center"><sub>doctor · cloud-backup push · docker update-check · system alerts</sub></p>

<p align="center"><img src="docs/generated/demo-market.svg" alt="FusionBox managed applications and cloud backup demo" width="720"></p>
<p align="center"><sub>managed app install/status · cloud-backup push-path · proxy subscription QR</sub></p>

<p align="center"><img src="docs/generated/demo-backup.svg" alt="FusionBox manifest v2 verification and restore rehearsal demo" width="720"></p>
<p align="center"><sub>manifest v2 per-file integrity · verify · restore --dry-run rehearsal</sub></p>

---

## Quick Start

**One-line install (recommended)**

```bash
# Install the latest version (missing dependencies are filled in automatically; the command itself needs curl or wget)
bash <(curl -fsSL https://raw.githubusercontent.com/motao123/FusionBox/main/install.sh)

# Install / roll back to a specific version (verifies that tag's SHA256SUMS; never falls back)
bash <(curl -fsSL https://raw.githubusercontent.com/motao123/FusionBox/main/install.sh) --version v1.75.0

# Common entry points (installs the fb / FB shortcuts too)
fusionbox                         # open the interactive main menu
fusionbox doctor                  # read-only environment self-check (--json for machines)
fusionbox update                  # update to the latest Release
fusionbox uninstall               # remove the FusionBox code (installed services stay untouched)
```

> [!WARNING]
> FusionBox needs root and changes system services, configuration and containers. Evaluate it in a rollback-capable environment or test machine first, and read [Honest Boundaries](#honest-boundaries) and [SECURITY.md](SECURITY.md); back up production first.

> [!NOTE]
> Read-only commands such as `help` and `doctor` do not require root and are a good way to inspect a host. For everything else, expand the [Command Reference](#command-reference) or the [online guide](https://motao123.github.io/FusionBox/guide.html).

| Item | Requirement |
|---|---|
| Supported systems | Debian / Ubuntu / CentOS / RHEL / Fedora / Alpine |
| CPU architecture | amd64 / arm64 |
| Privileges | root (read-only help and self-check also work as non-root) |
| Base dependencies | bash, curl or wget; the installer fills in the rest |
| Optional components | Docker + Compose v2 (managed apps, Compose backup and migration) |

Once installed, start with these entry points:

```bash
fusionbox system tools                # System toolbox (SSH/firewall/disk/user management/hardening wizard)
fusionbox market managed catalog      # Managed app marketplace (templates read live; deploy/backup/uninstall)
fusionbox network bench               # VPS benchmark matrix (YABS/Bench/return routing, etc.)
fusionbox doctor                      # Environment self-check (read-only; --json for machines)
fusionbox search ssh                  # Search help across all 9 modules by keyword
```

<details>
<summary><strong>Fallback install when GitHub is unreachable (CNB mirror, byte-identical assets)</strong></summary>

The installer automatically falls back to the CNB mirror when GitHub is unreachable (the latest tag is discovered from CNB's `-/releases/latest` redirect and still verified via SHA256). Manual download:

```bash
tag="$(curl -fsSI https://cnb.cool/code_free/FusionBox/-/releases/latest | sed -n 's#.*-/releases/tag/##p' | tr -d '\r')"
curl -fsSL "https://cnb.cool/code_free/FusionBox/-/releases/download/$tag/FusionBox-$tag.tar.gz" -o /tmp/fb.tar.gz
curl -fsSL "https://cnb.cool/code_free/FusionBox/-/releases/download/$tag/SHA256SUMS" -o /tmp/SHA256SUMS
(cd /tmp && sha256sum -c SHA256SUMS) && tar xzf /tmp/fb.tar.gz -C /tmp && bash /tmp/FusionBox/install.sh
```

</details>

<details>
<summary><strong>Help, completion and languages</strong></summary>

```bash
fusionbox lang en                     # switch UI language (zh_CN / en / auto)
fusionbox help                        # top-level help: 9 modules + global commands
fusionbox help system                 # module help (command list + live host status line)
fusionbox system help                 # equivalent spelling, identical body
fusionbox help sys                    # aliases also work (p/net/w/tools/m/ws/cl ...)
fusionbox panels docker help          # subcommands provide help too
fusionbox completion bash             # print the bash completion script
```

Help is read-only and works as non-root. Enable completion with `eval "$(fusionbox completion bash)"` (candidate subcommands are read from the installed `src/modules/*.sh` at completion time, so new subcommands need no table update).

> The last line of module help is a live, read-only probe of the host (Docker responsiveness and installed components, capped at 3 seconds); two calls on the same host can legitimately differ while the help body stays identical.

</details>

---

## Capability Map

| Module | Command | In one line |
|------|------|------|
| Proxy management | `fusionbox proxy` | Multi-backend proxy (Xray / v2ray / 233boy sing-box) |
| System management | `fusionbox system` | BBR, benchmarks, backups, SSH, firewall, cron, disk, timezone, trash, rescue guidance |
| Network tools | `fusionbox network` | IP lookup, streaming detection, speed tests, DNS, traceroute, port checks |
| Web deployment | `fusionbox web` | LNMP, SSL, 17 application deployments, reverse proxy, L4 forwarding, site backups |
| Panel tools | `fusionbox panels` | Full Docker management, BT Panel / 1Panel / FRP / Aria2 / Nezha monitoring |
| Application market | `fusionbox market` | 75 one-click installs (10 categories) + managed template lifecycle |
| WARP management | `fusionbox warp` | Cloudflare WARP install, Proxy mode, streaming unlock |
| Background workspace | `fusionbox workspace` | Numbered workspaces w1-w10 (tmux / screen auto-selected) |
| Cluster control | `fusionbox cluster` | Multi-machine batch management, game servers, OCI read-only identification, k command, Chinese quick-reference sheet |

<details>
<summary><strong>Expand: detailed capabilities of each module</strong></summary>

| Module | Detailed capabilities |
|---|---|
| `proxy` | Xray-core / v2ray-core / **233boy sing-box (recommended)**; protocols VLESS (incl. Reality), VMess, Trojan, Hysteria2, TUIC, Shadowsocks, SOCKS5; transports TCP / WebSocket / gRPC / HTTPUpgrade; automatic merge of multiple configs, share-link generation, per-backend validation of protocol combinations |
| `system` | System info, BBR (incl. BBR2 / BBRplus / modded / Lotserver / xanmod), CPU and disk benchmarks, network speed test, real-time monitoring, backup and restore, system cleanup; the toolbox adds SSH keys, firewall (UFW/iptables/Fail2Ban), cron, disk partitioning and mounting, one-click switching across 29 cities + custom IANA + NTP, trash, file manager, rsync sync jobs |
| `network` | IPv4/IPv6 and ISP info, Netflix/YouTube/ChatGPT/TikTok/Disney+/Bilibili unlock detection, upload/download speed tests, resolution comparison across multiple DNS servers, Traceroute, port probing, network interface management |
| `web` | One-click LNMP / LAMP install, site creation and Nginx virtual hosts, automatic certbot issuance (both validation routes supported: local Pebble and LE staging), databases and user privileges, 17 built-in application deployments, reverse proxy and load balancing, Stream L4 forwarding, site cloning, site data backups, tuning presets and brotli |
| `panels` | Docker install and full management (containers/images/Compose/networks/volumes/cleanup/backup and migration/daemon.json), container port blocking (DOCKER-USER), BT Panel / 1Panel / X-UI, Aria2 / Rclone / FRP / Nezha monitoring; rclone cloud backup `push-path` / `verify` / `restore` (manifest v2 per-file verification and `--dry-run` rehearsal) |
| `market` | 75 applications, 10 categories; the `managed` subcommand is a data-driven Compose lifecycle (next section) |
| `warp` | WARP install and uninstall, Proxy mode (does not drop SSH), IP and unlock status detection, outbound configuration examples |
| `workspace` | Numbered workspaces w1-w10, tmux / screen auto-selection, supports command injection |
| `cluster` | Add and remove nodes, batch execution, file sync, SSH outbound favorites; game servers (Minecraft Java/Bedrock, Terraria, Palworld); OCI read-only identification and keep-alive status; `k` command shortcuts |

</details>

---

## Managed Application Market

`fusionbox market managed` is a data-driven Compose lifecycle: digest-pinned images, localhost publishing, memory/CPU/PID limits, real health checks and disk preflight, with entry points for install, status, update, backup, uninstall and reinstall; real-machine acceptance covers single-container, multi-container and declarative entries, and the exact verification scope for each entry follows its template description and [Honest Boundaries](#honest-boundaries).

The catalog currently holds **22 entries**: 10 built-in templates plus 12 declarative entries (including the declarative example ntfy-v1 and the non-installable security fixture docker-admin-example). Templates, image digests, ports and health checks follow the actual output of `fusionbox market managed catalog --json`; the source and privilege boundary of each declarative entry are explicit in the catalog JSON rather than hidden conventions.

| Template | Source | localhost port | In one line |
|---|---|---|---|
| nginx | Built-in | 8080 | Static site (read-only content volume, domain mapping supported) |
| ntfy | Built-in | 8081 | Local notifications (24h SQLite cache, no auth, no attachments) |
| uptime-kuma | Built-in | 8082 | Uptime checks / status pages |
| ddns-go | Built-in | 8083 | Dynamic DNS updater with web UI |
| new-api | Built-in | 8084 | LLM API gateway and billing (set an admin right after first start) |
| lobe-chat | Built-in | 8085 | Aggregates ChatGPT / Claude / Gemini / Ollama |
| open-webui | Built-in | 8086 | Self-hosted Ollama / OpenAI chat frontend |
| n8n | Built-in | 8087 | Workflow automation (SQLite in a named volume) |
| openlist | Built-in | 8088 | Multi-storage file list / WebDAV (Alist fork) |
| navidrome | Built-in | 8089 | Music streaming (data + music volumes, music read-only) |
| vocechat | Declarative | 3009 | Self-hosted team instant messaging |
| umami | Declarative | 8090 | Privacy-friendly web analytics (PostgreSQL; default admin / umami on first start, change password and APP_SECRET before production) |
| rocketchat | Declarative | 8091 | Open-source team chat (MongoDB; admin via first-visit web wizard; single-node Mongo mode) |
| docker-admin-example | Declarative (non-installable) | 8092 (fixture) | Security fixture: explicit Docker-socket privilege classification, not installable |
| ntfy-v1 | Declarative (example) | 8095 | Declarative catalog example: pinned local ntfy notification service |
| litellm | Declarative | 8097 | Model gateway for 100+ LLM APIs (+PostgreSQL; secrets are generated at install into a 0600 file) |
| twofauth | Declarative | 8098 | Self-hosted 2FA (TOTP / HOTP / Steam Guard; Laravel + SQLite) |
| nexterm | Declarative | 8099 | Self-hosted SSH / VNC / RDP / SFTP console (no Docker socket) |
| vaultwarden | Declarative | 8100 | Open-source Bitwarden-compatible password manager (sign-ups close after the first account; optional ADMIN_TOKEN) |
| memos | Declarative | 8101 | Self-hosted lightweight notes / microblog (Go + SQLite, private by default, first user is admin) |
| actual-budget | Declarative | 8102 | Local-first budgeting app (1001:1001, cap_drop ALL) |
| changedetection | Declarative | 8103 | Web page change monitoring (HTTP by default; Playwright fetch optional) |

> The table is a manually maintained catalog snapshot; after adding, revoking or re-pinning an entry, trust `fusionbox market managed catalog --json` and the managed-app help. Fixtures marked "non-installable" exist only to verify high-privilege classification and refusal paths.

---

## Quality & Verification

> The code is functionally identical to v1.74.0; the data below comes from local and server regression on the final v1.74.0 commit plus the static gates for the 1.75.0 documentation revision. Historical real-machine acceptance is labelled separately and never presented as a current result.

| Layer | Current result |
|---|---|
| Fast regression | `bash tests/run_checks.sh`: **257 / 257** (Linux static gate) |
| Full regression | `bash tests/comprehensive_test.sh`: **bash 3 + Python 57 modules, RC=0** |
| Backup/restore suites | manifest **31 / 31**, restore **144 / 144**, hardening **9 / 9**, paths **17 / 17**, cloud-backup **48 / 48** |
| Real environment | Debian 13 verification server: v1.74.0 deployed + real rclone v1.76.1 end-to-end **59 / 59**; v1.73 POSIX security probe **27 / 27**; `doctor` OK 10 / WARN 0 / FAIL 0 |
| Real-machine acceptance scripts | historical v1.43.10 baseline (fresh Ubuntu 22.04) **9 / 9**; `two_host.sh` re-run on Debian 13 on 2026-12-19 **36 / 36** |

> `tests/` assets are not published: they live only locally and on the verification server (`.gitignore` plus the `.gitattributes` `export-ignore` double lock), and release packages exclude them; full regression runs locally and on the verification server.

CI performs static checks only (same policy on GitHub and CNB): script syntax, Python bytecode, i18n bilingual contract, README bilingual gate, version consistency and upstream URL liveness audit; tags trigger the Release build, SBOM and SHA256SUMS.

<details>
<summary><strong>Historical real-machine acceptance baseline (v1.43.10, fresh Ubuntu 22.04, Docker CE 29.8.1 + Compose v5.5.1)</strong></summary>

| Real-machine acceptance script | Coverage | Count |
|---|---|---|
| `container_lifecycle.sh` | Full container lifecycle | 17 / 17 |
| `market_app_expansion.sh` | Managed template install -> HTTP -> uninstall keeps volumes -> reinstall reusing data | 11 / 11 |
| `market_multicontainer.sh` | Multi-container (umami + PostgreSQL): dependency order, image swap, rollback, data reuse | 34 / 34 |
| `two_host.sh` | Two-host orchestration, sshout connect, rsync remote, disaster-recovery transfer (second host played by a container) | 36 / 36 |
| `openssh_switch.sh` | OpenSSH candidate switch and rollback (container plays production; host config asserted unchanged) | 32 / 32 |
| `acme_pebble.sh` | Local Pebble: issue -> managed TLS assembly -> real renewal -> rollback on failure | 25 / 25 |
| `acme_staging.sh` | Let's Encrypt staging: real DNS + real HTTP-01 issuance | 16 / 16 |
| `netopt_sysctl.sh` | Real kernel network parameter changes + snapshot restore with zero drift | 11 / 11 |
| `cloudflare_guard.sh` | CF load-adaptive shield on + API IP ban (minimal-privilege Token) | 21 / 21 |

</details>

---

## Recent Changes

> Current version **v1.75.0**

<!-- Release slot: when the next version ships, replace this section with a 3-5 line summary; archive the replaced full version paragraphs in the maintainer changelog (reverse chronological order). -->

- **README overhaul**: following the information architecture of well-regarded open-source projects such as Coolify, Nezha Monitoring, Komari, 1Panel and Uptime Kuma, added sections for "What Is FusionBox", "Key Features", "Demo", "Quality & Verification" and "Contributing", and refreshed badges, contents, quick start, upgrade and uninstall entry points so a new reader sees the positioning, audience and next step above the fold
- **Fact and claim corrections**: the managed-app table now lists all 22 entries (10 built-in + 12 declarative, including a declarative example and a non-installable security fixture); quality data updated to `run_checks` 257/257, comprehensive bash 3 + Python 57, dedicated manifest/restore suites and real-rclone end-to-end 59/59; i18n 3486 keys; historical v1.43.10 data is labelled separately as a historical baseline
- **Brand visuals and entry points**: added the terminal icon `docs/generated/logo.svg` and the backup/restore-rehearsal demo `docs/generated/demo-backup.svg`; unified links to docs, roadmap, release records, Discussions, Issues, contributing guide and security policy; functionality is unchanged from v1.74.0 with no breaking changes

---

## Command Reference

Grouped by module and collapsed below, all commands and descriptions kept verbatim (expand to view):

<details>
<summary><strong>Quick reference for commands used across modules</strong></summary>

```bash
fusionbox system users           # User management (list/add/del/sudo/unsudo/passwd)
fusionbox system hardening       # SSH hardening: create a key-based user and tighten root login
fusionbox system fail2ban        # Fail2Ban panel (status/unban/logs/params/uninstall)
fusionbox system env             # Environment variable management (list/show/check/edit)
fusionbox system rsync           # rsync sync jobs (add/list/run/cron)
fusionbox system file            # File manager (ls/cat/cp/mv/del/tar/send)
fusionbox panels docker port-block  # Container port blocking (DOCKER-USER, list/add/del)
fusionbox panels docker uninstall   # One-click Docker uninstall (YES gate)
fusionbox workspace work            # Numbered workspaces (tmux w1-w10, command injection)
fusionbox cluster sshout            # SSH outbound favorites (add/list/rm/connect)
fusionbox market managed install uptime-kuma / ddns-go   # Managed template expansion
fusionbox market managed install new-api                 # Managed template for an LLM API gateway
fusionbox market managed install lobe-chat/open-webui/n8n/openlist/navidrome  # Five new templates
fusionbox market managed install vaultwarden/memos  # Managed apps (password manager / lightweight notes)
fusionbox market managed install actual-budget/changedetection  # Managed apps (budgeting / web change monitor)
fusionbox web tune                  # Tuning presets (standard/high/restore)
fusionbox web brotli                # brotli compression switch
fusionbox web clone                 # Site cloning (files + config + optional WP database)
fusionbox web uninstall-lnmp        # Uninstall LNMP (YES gate + config backup)
fusionbox update --cron on|off      # Automatic update switch (weekly)
fusionbox doctor                   # Read-only environment self-check (--json for machines)
fusionbox search <keyword>         # Search help text across modules
fusionbox completion bash          # Print bash completion script
fusionbox status --json             # Machine-readable status snapshot (non-root ok)
fusionbox market managed catalog --json  # Machine-readable managed catalog
fusionbox market official installed # Upstream-script install registry
fusionbox metrics                  # Prometheus text metrics (--textfile for node_exporter)
fusionbox mcp                      # Read-only MCP stdio server (for AI agents)
fusionbox cluster health --json    # Aggregate health check across nodes
fusionbox panels docker logs <NAME> --tail 200  # Container logs (last 200 lines)
fusionbox panels docker stats [NAME] [--json]  # Container resource snapshot (--json = NDJSON)
fusionbox panels docker update-check [--json]  # Compare image digests with the registry (update check)
fusionbox panels docker auto-update [--dry-run] [--json]  # Update outdated images with health checks and rollback (schedule for cron)
fusionbox panels cloud-backup push <FILE> <remote:path>  # rclone cloud backup targets (status/push/pull/list)
fusionbox panels cloud-backup schedule install <remote:dir>  # Daily off-site backup of registered projects (--hour / --keep / --include)
fusionbox panels cloud-backup push-path /etc/fusionbox r2:mybucket/fusionbox  # Archive any file/dir as tar.gz and upload
fusionbox panels cloud-backup verify <REMOTE:FILE> [--sha256 <HEX>]  # Download and verify SHA-256, tar.gz integrity and member safety
fusionbox panels cloud-backup restore <REMOTE:FILE> /root/restore --confirm  # Safely restore into a new or empty directory (no overwrite)
fusionbox panels cloud-backup restore <REMOTE:FILE> /root/restore --confirm --dry-run  # Restore rehearsal: verify manifest, target and headroom; create no target or staging
fusionbox network ddns run --json  # Cloudflare DDNS updater (set/show/install/status/off)
fusionbox network tunnel cloudflared install --token-stdin  # Cloudflare Tunnel one-click install (systemd)
fusionbox market managed outdated [--json]  # Check managed apps for catalog updates
fusionbox report --html <FILE>     # Render self-contained HTML health report (- for stdout)
```

</details>

<details>
<summary><strong>1. Proxy management (<code>fusionbox proxy</code>)</strong></summary>

Multi-backend generic proxy management with one-click install and configuration:

- **Supported backends**: Xray-core, v2ray-core, **233boy/sing-box (recommended)** (Clash.Meta uses a config schema incompatible with the Xray JSON this module generates, so it is neither installed nor managed here)
- **Supported protocols**: VLESS (incl. Reality), VMess, Trojan, Hysteria2, TUIC, Shadowsocks, SOCKS5
- **Transports**: TCP, WebSocket, gRPC, HTTPUpgrade
- **Config management**: automatic merge of multiple configs, share-link generation
- **Protocol fit**: FusionBox's own config generation targets the Xray/v2ray cores; the sing-box backend is handed to the community best-practice [233boy/sing-box](https://github.com/233boy/sing-box) script (it creates a REALITY config during install and supports all protocols such as TUIC/Hysteria2); when you add a config, protocol combinations unsupported by the backend are validated and rejected

```bash
fusionbox proxy install          # Install a proxy core (pick 1 of 3, sing-box goes through the 233boy script)
fusionbox proxy add              # Add a proxy config (protocol validated against the backend)
fusionbox proxy sb               # Enter the 233boy sing-box interactive main menu
fusionbox proxy sb add           # Pass-through: add a sing-box config (same as sing-box add)
fusionbox proxy sb url           # Pass-through: generate a share link
fusionbox proxy list             # List all configs
fusionbox proxy start            # Start the proxy service
fusionbox proxy stop             # Stop the proxy service
fusionbox proxy restart          # Restart the proxy service
fusionbox proxy status           # Show proxy status (incl. 233boy sing-box instances)
fusionbox proxy url <name>       # Generate a share link (--qr terminal QR / --png 0600 image)
fusionbox proxy sub              # Export a subscription (default: base64; --links: plain; -o: 0600 file)
fusionbox proxy sub server install  # Local subscription HTTP service (token auth, systemd)
fusionbox proxy user add <NODE> <USER> --quota-gb 10  # Multi-user & quota (usage/enforce/schedule)
fusionbox proxy del <name>       # Delete a config
fusionbox proxy bbr              # Enable BBR acceleration
```

</details>

<details>
<summary><strong>2. System management (<code>fusionbox system</code>)</strong></summary>

Comprehensive system operations tooling:

**Basic functions:**
- **System info**: detailed CPU, memory, disk, network, kernel and virtualization info
- **BBR management**: full BBR/BBR2/BBRplus/modded/Lotserver/xanmod management
- **Performance tests**: CPU benchmark, disk I/O test, network speed test
- **Real-time monitoring**: CPU/memory/disk/network live monitoring panel
- **Backup and restore**: one-click backup and restore of system configuration
- **System cleanup**: package cache, logs, temp files, Docker garbage

**System tools (`fusionbox system tools`):**
- **SSH key management**: add/generate/delete keys, disable password login
- **Firewall management**: UFW/iptables, port switching, IP bans, Fail2Ban
- **Cron management**: add/remove/edit cron entries, automatic backup/cleanup
- **Disk management**: partition/format/mount/expand/large-file scan/directory sizes
- **Timezone management**: one-click switching across 29 common cities (Asia/Europe/America/Oceania/Africa) + custom IANA timezones + NTP sync
- **Trash management**: safe delete/restore/empty
- **One-shot OS reinstall**: calls the upstream [bin456789/reinstall](https://github.com/bin456789/reinstall) (GPL-3.0); KVM/dedicated servers only, interactive terminal only, double YES gate, the script's SHA256 fingerprint is shown before running; **destroys all data and cannot be undone**; targets include Debian/Ubuntu/Alpine and custom DD images

```bash
fusionbox system info            # Show system information
fusionbox system bbr             # BBR management
fusionbox system benchmark       # Run performance tests
fusionbox system monitor         # Real-time system monitoring
fusionbox system backup          # Back up system configuration
fusionbox system update          # Update system packages
fusionbox system clean           # System cleanup
fusionbox system tools           # System tools submenu
fusionbox system reinstall       # One-shot OS reinstall (TTY only, YES gate, irreversible)
fusionbox system health-check    # Scheduled health check (install/uninstall/status/run)
fusionbox system audit            # Read-only security baseline audit (--json; --save/--history)
fusionbox system alerts           # Certificate expiry and disk trend reminders (--json)
fusionbox system tasks --json     # Scheduled task status and log overview (--lines N for log tails)
fusionbox system sshkey          # SSH key management
fusionbox system firewall        # Firewall management
fusionbox system cron            # Cron job management
fusionbox system disk            # Disk management
fusionbox system timezone        # Timezone management
fusionbox system trash           # Trash management
```

</details>

<details>
<summary><strong>3. Network tools (<code>fusionbox network</code>)</strong></summary>

Practical network diagnosis and testing tools:

- **IP lookup**: IPv4/IPv6 addresses, geolocation, ISP information
- **Streaming detection**: Netflix, YouTube, ChatGPT, TikTok, Disney+, Bilibili and more
- **Speed test**: download/upload speed test
- **DNS test**: resolution speed compared across multiple DNS servers
- **Traceroute**: path analysis
- **Port check**: remote port open-state check
- **Ping test**: connectivity test

```bash
fusionbox network ip             # Look up the IP address
fusionbox network streaming      # Streaming unlock detection
fusionbox network speedtest      # Network speed test
fusionbox network nic            # Network interface management (list/info/up/down)
fusionbox network dns            # DNS resolution test
fusionbox network trace <host>   # Traceroute
fusionbox network ping <host>    # Ping test
fusionbox network port <ip> <port> # Port check
```

</details>

<details>
<summary><strong>4. Web deployment (<code>fusionbox web</code>)</strong></summary>

One-click build of a web runtime environment and application deployment:

**Basic environment:**
- **LNMP/LAMP**: Nginx/Apache + MySQL/MariaDB + PHP one-click install
- **Site management**: quick site creation, Nginx virtual host configuration
- **SSL certificates**: Certbot automatic Let's Encrypt certificate issuance
- **Database management**: MySQL/MariaDB create database, create user, manage privileges

**LDNMP application one-click deployment (`fusionbox web deploy`):**

| Category | Applications |
|------|------|
| Content management | WordPress, Typecho, Halo, Discuz! Q |
| Netdisk and files | KodExplorer, Nextcloud, Alist |
| Video and media | AppleCMS, Emby, Jellyfin |
| Forums and communities | Flarum, LinkStack |
| Tools and services | Bitwarden, Uptime Kuma, IT-Tools, Memos, Vaultwarden |

**Reverse proxy (`fusionbox web proxy`):**
- HTTP reverse proxy
- HTTPS reverse proxy (automatic SSL)
- Load balancing (multiple backends)

**Stream L4 proxy (`fusionbox web stream`):**
- TCP/UDP port forwarding

**Site data management (`fusionbox web sitedata`):**
- One-click backup/restore of site data
- Local config supports scheduled archiving; the legacy remote full-job creation entry is disabled, existing jobs need manual review

```bash
fusionbox web lnmp               # Install the LNMP environment
fusionbox web site               # Create a site
fusionbox web ssl                # Request an SSL certificate
fusionbox web deploy             # LDNMP application deployment
fusionbox web wordpress          # Quick WordPress deployment
fusionbox web proxy              # Reverse proxy management
fusionbox web stream             # Stream L4 port forwarding
fusionbox web sitedata           # Site data management
```

</details>

<details>
<summary><strong>5. Panels and tools (<code>fusionbox panels</code>)</strong></summary>

Server panels and common tool management:

**Full Docker management (`fusionbox panels docker`):**
- One-click Docker install; `fusionbox panels docker uninstall` performs a complete one-shot uninstall (containers/images/volumes/networks/packages, data optionally kept, YES gate)
- Container management (start/stop/restart/delete/logs/terminal/resource usage)
- Image management, Docker Compose project management
- The legacy container port switch is disabled (DNAT mapping missing); the IPv6 network config entry is kept
- daemon.json editing (registry mirrors/log limits/DNS)
- Backup/migrate/restore (containers/images/Compose projects)
- Network management / volume management / garbage cleanup

**Server panels:** BT Panel, 1Panel, X-UI one-click install

**Practical tools:** Aria2, Rclone, FRP intranet penetration, Nezha monitoring

```bash
fusionbox panels docker          # Full Docker management
fusionbox panels bt              # Install the BT Panel
fusionbox panels frp             # Install FRP intranet penetration
fusionbox panels aria2           # Install Aria2
fusionbox panels rclone          # Configure Rclone
fusionbox panels nezha           # Install Nezha monitoring
```

</details>

<details>
<summary><strong>6. Application market (<code>fusionbox market</code>)</strong></summary>

75 common applications with one-click install across ten categories (counts follow the actual output of `fusionbox market list`):

| Category | Applications |
|------|------|
| Development tools | Git, Python3, Node.js, Go, Rust, Redis, Memcached, SQLite |
| Network tools | Wget, Curl, Netcat, Socat, MTR, Iperf3, Nmap, Speedtest, FRP, Rclone |
| System tools | Htop, Btop, Glances, Nano, Vim, Unzip, Zip, Fail2Ban, UFW, Certbot, rsync, cron, supervisor, Prometheus |
| Web services | Nginx, Apache, Caddy, PHP, MySQL, PostgreSQL, phpMyAdmin, WordPress |
| Proxy tools | Shadowsocks, V2ray, Xray, HAProxy |
| Media tools | FFmpeg, ImageMagick, ExifTool |
| Container related | Docker CE, Docker Compose, Portainer, cAdvisor |
| Monitoring tools | Netdata, Glances, Bashtop, Neofetch, Fastfetch |
| Security tools | ClamAV, Rkhunter, Lynis, Unattended-upgrades |
| Utility tools | Aria2, FileBrowser, Gost, Warp, 7zip, Tmux, JQ, yq, Tree, Lsof, Strace, Tcpdump |

```bash
fusionbox market list            # List all applications
fusionbox market search <keyword> # Search applications
fusionbox market install <app>   # Install an application
fusionbox market remove <app>    # Remove an application
fusionbox market category        # Browse by category
```

</details>

<details>
<summary><strong>7. WARP management (<code>fusionbox warp</code>)</strong></summary>

Cloudflare WARP management, used to unlock streaming via proxied outbound traffic:

- **Safe mode**: Proxy mode (SOCKS5 proxy) by default, it does not drop your SSH session
- **Install/uninstall**: one-click install of the Cloudflare WARP client
- **IP check**: show the original IP and the WARP IP
- **Streaming unlock**: detect the WARP unlock status
- **Proxy config**: Xray/sing-box outbound configuration examples

```bash
fusionbox warp install           # Install WARP
fusionbox warp on                # Turn WARP on (Proxy mode)
fusionbox warp off               # Turn WARP off
fusionbox warp status            # Show WARP status
fusionbox warp ip                # Show IP / streaming unlock
fusionbox warp proxy             # Proxy configuration notes
```

</details>

<details>
<summary><strong>8. Background workspace (<code>fusionbox workspace</code>)</strong></summary>

Terminal session management:

- **Screen management**: create/list/attach/kill screen sessions
- **Tmux management**: create/list/attach/kill tmux sessions

```bash
fusionbox workspace screen       # Screen management
fusionbox workspace tmux         # Tmux management
fusionbox workspace list         # List all background sessions
```

</details>

<details>
<summary><strong>9. Cluster control and tools (<code>fusionbox cluster</code>)</strong></summary>

Multi-server management and practical tools:

**Cluster management:** add/remove nodes, run commands in batches, sync files

**Game servers (`fusionbox cluster game`):**
- Minecraft Java Edition (Paper), Minecraft Bedrock Edition
- Terraria, Palworld

**Oracle Cloud (`fusionbox cluster oracle`):** OCI read-only identification, managed/legacy keep-alive status check; the lookbusy load install still awaits a pinned image and isolated acceptance

**k command shortcuts (`fusionbox cluster kcmd`):**
```bash
k=fusionbox  ks=system  kb=bbr  kn=network
kw=web  kp=proxy  kd=docker  km=market
```

```bash
fusionbox cluster add            # Add a cluster node
fusionbox cluster exec <cmd>     # Run a command in batches
fusionbox cluster sync           # Sync files to the cluster
fusionbox cluster game           # Game server deployment
fusionbox cluster oracle detect  # OCI read-only identification
fusionbox cluster oracle status  # Managed/legacy keep-alive status
fusionbox cluster kcmd           # Configure the k command shortcuts
```

</details>

---

## Honest Boundaries

- **Verification claims are strictly tiered**: local mocks / isolated fixtures / real-machine tests / unverified; see [Quality & Verification](#quality--verification) for current data and historical baselines, without passing history off as current
- **Closed credential-dependent items**: Cloudflare integration (v1.41.0, least-privilege Token verified on real hosts) and both ACME issuance routes (v1.39.0, local Pebble + Let's Encrypt staging real HTTP-01)
- **Still requiring real conditions**: Telegram delivery (needs a bot token), real OCI instances (Oracle trio), real shutdown branch, real model API conversations; OCI G32 only identifies read-only, while lookbusy load, oci-helper (G33) and root/IPv6 (G34) are not implemented yet
- **Backup boundary**: manifest v2 verifies content hashes and metadata consistency; to prevent whole-archive replacement on the remote, pin the archive digest with `--sha256`; `restore --dry-run` downloads to a private temporary directory and cleans it up on exit, creating neither the target nor staging; it is a preflight and cannot prove the target is writable or that rename/chown will succeed
- **Per-app verification scope** follows each template description; declarative examples and non-installable fixtures do not count toward lifecycle coverage, and unverified items are not presented as verified
- **Anonymous usage statistics are off by default** and can be explicitly enabled during initial interactive installation; only a random installation ID, version, coarse system/architecture and fixed events are sent
- The telemetry Worker is deployed with Cloudflare D1 aggregation; Pages shows deduplicated cumulative anonymous installations
- **Bilingual parity**: core layer and all 9 module layers use language packs (zh_CN / en, 3486 keys each, key-for-key parity); English mode has no Chinese; zero untranslated strings across the repository (enforced key by key by `scripts/i18n_audit.py`)
- Raw output and brand names from third-party tools (docker/certbot/apt) are not translated
- Commercial ad systems, affiliate promotion and the private KPanel/.kpb protocol are out of scope

---

## Contributing

Contributions are welcome through any of the channels below; see [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow:

- **Questions / ideas / experience**: start a thread in [GitHub Discussions](https://github.com/motao123/FusionBox/discussions)
- **Reproducible bugs / feature requests**: file an issue via [GitHub Issues](https://github.com/motao123/FusionBox/issues) using the templates; redact sensitive data first
- **Code and documentation**: search existing issues and discussions first, follow [CONTRIBUTING.md](CONTRIBUTING.md), and make sure CI static gates pass; maintainers run the full tests locally and on the verification environment
- **Security vulnerabilities**: do not disclose publicly; report privately per [SECURITY.md](SECURITY.md)
- **Roadmap feedback**: add your use case to the matching discussion or issue for [ROADMAP.md](ROADMAP.md)
- If FusionBox helps you, please give it a Star or share it with someone who needs it.

---

## Appendix

<details>
<summary><strong>System requirements</strong></summary>

- **Operating systems**: Debian / Ubuntu / CentOS / RHEL / Fedora / Alpine
- **Architectures**: amd64 (x86_64) / arm64 (aarch64)
- **Privileges**: needs to run as root
- **Dependencies**: bash, curl or wget (the installer fills in missing dependencies automatically; the managed application market and Compose backup/migration need Docker + `docker compose` v2)

</details>

<details>
<summary><strong>Usage and exit codes</strong></summary>

```bash
# Main menu (run without arguments)
fusionbox

# Module commands
fusionbox proxy       # Proxy management
fusionbox system      # System management
fusionbox network     # Network tools
fusionbox web         # Web deployment
fusionbox panels      # Panels and tools
fusionbox market      # Application market
fusionbox warp        # WARP management
fusionbox workspace   # Background workspace
fusionbox cluster     # Cluster control

# System commands
fusionbox status      # System status overview
fusionbox version     # Show the version
fusionbox update      # Update FusionBox
fusionbox privacy status|on|off|reset-id  # Anonymous statistics (off by default)
fusionbox lang zh_CN|en|auto             # UI language (switchable at any time, readable without root)
fusionbox uninstall   # Uninstall FusionBox itself (leaves the services installed by the modules alone)
```

Exit code convention for unknown commands:

```bash
fusionbox network bogus
# [ERROR] Unknown subcommand: bogus
# [INFO]  Usage: fusionbox network help      show every command of this module
# [INFO]        fusionbox help network       show this module's detailed help
# [INFO]        fusionbox network            enter the interactive menu
# Exit code 2 (0 on success, 1 for an unknown module)
```

Design intent: a mistyped command gets you an actionable next step and **does not enter the interactive menu** - the menu would block in scripts/CI.

</details>

<details>
<summary><strong>Configuration file</strong></summary>

`~/.config/fusionbox/config.yaml` only declares keys **that are actually read**, so you never "flip a switch that does nothing":

| Key | Effect |
|---|---|
| `general.lang` | Output language `auto` / `zh_CN` / `en` |
| `general.stats` | Anonymous statistics (off by default, same as `fusionbox privacy`) |
| `general.color` | `false` turns off all ANSI colors (handy for log redirection) |
| `system.monitor_interval` | Refresh interval of `fusionbox system monitor` (seconds) |
| `system.backup_dir` | Default directory for `fusionbox system backup\|restore` |
| `network.speedtest_server` | Speed test node: `auto` or a numeric node ID |
| `panels.bt_install_code` | Baota installation channel code (reported to bt.cn install statistics for attribution; not a credential) - leave empty to install without it |

Settings such as automatic updates that are not in this file: their real owner is named in the note at the end of the file.

</details>

<details>
<summary><strong>Project structure</strong></summary>

```
FusionBox/
├── fusion.sh / install.sh / version.txt   # entry point, installer and version anchor
├── configs/config.yaml                    # only configuration that is actually read
├── src/
│   ├── init.sh                            # initialization script
│   ├── modules/                           # 9 modules: proxy/system/network/web/panels/market/warp/workspace/cluster
│   ├── lib/                               # shared libraries: safe_archive, remote_backup, archive, compose_backup, market_apps, tasks, ...
│   └── i18n/                              # zh_CN.sh / en.sh language packs
├── templates/                             # Nginx / Docker templates
├── docs/                                  # Pages source (index.html / guide.html / generated/*) and release-notes.md
├── scripts/                               # CI static gates, docs fact checks, i18n audit and SBOM helpers
├── .github/workflows/                     # GitHub Actions; .cnb.yml is the CNB pipeline
└── tests/                                 # local/verification-server test assets (not published)
```

> Regression checks and behavioral tests (tests, including real-machine acceptance scripts) are **not published with the repo**: they live only locally and on the verification server, and full regression runs locally and on real hardware; release packages exclude tests via export-ignore.

</details>

<details>
<summary><strong>Documentation index</strong></summary>

- [Project home page (Pages)](https://motao123.github.io/FusionBox/)
- [User guide (Pages)](https://motao123.github.io/FusionBox/guide.html)
- [Release notes](docs/release-notes.md)
- [Public roadmap (ROADMAP.md)](ROADMAP.md)
- [Contributing guide (CONTRIBUTING.md)](CONTRIBUTING.md)
- [Security policy (SECURITY.md)](SECURITY.md)
- [Code of conduct (CODE_OF_CONDUCT.md)](CODE_OF_CONDUCT.md)
- [GitHub Discussions (Q&A / ideas / show and tell)](https://github.com/motao123/FusionBox/discussions)
- [GitHub Issues (bugs / feature requests)](https://github.com/motao123/FusionBox/issues)
- [GitHub Releases (version history, checksums and SBOM)](https://github.com/motao123/FusionBox/releases)

</details>

---

## Acknowledgements

Thanks to **Mianhua Cloud** for supporting this project: a quality network provider, [www.88sup.com](https://www.88sup.com).

The README's information architecture was informed by the presentation of excellent open-source projects including [Coolify](https://github.com/coollabsio/coolify), [Nezha Monitoring](https://github.com/nezhahq/nezha), [Komari](https://github.com/komari-monitor/komari), [1Panel](https://github.com/1Panel-dev/1Panel) and [Uptime Kuma](https://github.com/louislam/uptime-kuma); our thanks to them.

## License

MIT License (see the [LICENSE](LICENSE) file in the repository root)
