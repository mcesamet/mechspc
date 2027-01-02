# MECHSPC development launcher

This unsigned development build is for local evaluation with example data. Engineering validation and independent review are still in progress. Use a trusted machine and a local Docker engine. The example stack uses local development credentials.

## Before you start

- Install Docker Desktop on Windows or macOS, or Docker Engine with Compose v2 and BuildKit on Linux. Start Docker in Linux container mode. The containers require Linux x86-64. On Apple silicon enable amd64 emulation. The first build needs internet access, several GB of disk space and time to compile the solvers.
- Compare the SHA-256 hash of the ZIP with the corresponding entry in SHA256SUMS.txt. Use PowerShell Get-FileHash on Windows, shasum -a 256 on macOS or sha256sum on Linux. A checksum detects corruption. These packages have no code signature or Apple notarization. Follow your organization's software policy. If the executable is blocked, use the documented Docker workflow from source.
- Extract the complete ZIP into a fresh directory. Keep the workbench folder next to the executable. Open a terminal in the extracted folder.

Read [installation, backup and rollback](workbench/docs/DISTRIBUTION.md) before switching versions. Run `verify` after extraction. The launcher checks all bundled workbench files, so keep local tools, configurations, backups and generated files elsewhere. Set `MECHSPC_ACCESS_DIR` on every command for file-based permissions. Compose environment files are disabled.

## Run

On Windows x64, use PowerShell.

```powershell
.\mechspc.exe
```

On Linux x64 or macOS, use Terminal. If your archive utility omitted file permissions, restore the launcher's executable bit first.

```sh
chmod +x ./mechspc
./mechspc
```

The launcher builds and starts the containers, then opens [the workbench](http://127.0.0.1:3810). If the browser does not appear, open that link manually. Closing the browser leaves the stack running.

| Command after the executable name | Effect |
| --- | --- |
| `--version` | Print source commit, platform and development identifier without Docker |
| `verify` | Check the extracted workbench against the manifest pinned in this executable |
| `backup NEW_DIRECTORY` | Save the quiet PostgreSQL database and print a digest to retain separately |
| `verify-backup DIRECTORY DIGEST` | Check backup bytes locally |
| `restore-check DIRECTORY DIGEST` | Restore a trusted backup in a disposable isolated database and compare five tables |
| `restore-copy DIRECTORY DIGEST` | Keep a verified separate volume. Read the recovery guide before selecting it |
| `check` | Validate the Compose configuration without starting services |
| `start` | Start without opening a browser |
| `status` | List services |
| `logs` | Show the last 100 log lines per service. Check for private information before sharing |
| `stop` | Stop services and keep data |

For example, use `./mechspc stop` or `.\mechspc.exe stop`. The launcher uses the Compose project `mechspc-development` and port 3810. Launches on the same Docker engine share the project's database. Back up data before changing builds. Do not run multiple copies together. The standard source setup uses a separate project by default.

For scientific workers, MCP, security notes and build instructions see the [repository](https://github.com/mcesamet/mechspc). This download contains the core workbench and its build inputs. It does not include prebuilt containers or optional workers.

## Workbench and optional integrations

Stop an older alpha instance before using port 3810. Development builds use a separate Compose project and database. Existing alpha records remain in the alpha volume. Transfer a project through Exchange or back up prior data before migration.

Open the included workbench folder for the [MCP bridge](workbench/docs/MCP.md), [mission tools](workbench/docs/RADIO.md#offline-mission-search) and [simulation workers](workbench/docs/SIMULATION.md). Set MECHSPC_PORT to 3810 for the bridge. These optional tools require their own dependencies. The launcher starts the core stack only.
