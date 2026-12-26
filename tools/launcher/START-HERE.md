# MECHSPC development launcher

This unsigned alpha is for local evaluation with example data. Engineering validation and independent review are still in progress. Use a trusted machine and a local Docker engine. The example stack uses local development credentials.

## Before you start

- Install Docker Desktop on Windows or macOS, or Docker Engine with Compose v2 and BuildKit on Linux. Start Docker in Linux container mode. The containers require Linux x86-64. On Apple silicon enable amd64 emulation. The first build needs internet access, several GB of disk space and time to compile the solvers.
- Compare the SHA-256 hash of the ZIP with the corresponding entry in SHA256SUMS.txt. Use PowerShell Get-FileHash on Windows, shasum -a 256 on macOS or sha256sum on Linux. A checksum detects corruption. These packages have no code signature or Apple notarization. Follow your organization's software policy. If the executable is blocked, use the documented Docker workflow from source.
- Extract the complete ZIP into a fresh directory. Keep the workbench folder next to the executable. Open a terminal in the extracted folder.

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
| `--version` | Print source commit, platform and alpha version without Docker |
| `check` | Validate the Compose configuration without starting services |
| `start` | Start without opening a browser |
| `status` | List services |
| `logs` | Show the last 100 log lines per service. Check for private information before sharing |
| `stop` | Stop services and keep data |

For example, use `./mechspc stop` or `.\mechspc.exe stop`. The launcher uses the Compose project `mechspc-alpha` and port 3810. Launches on the same Docker engine share the project's database. Back up data before changing builds. Do not run multiple copies together. The standard source setup uses a separate project by default.

For scientific workers, MCP, security notes and build instructions see the [repository](https://github.com/mcesamet/mechspc). This download contains the core workbench and its build inputs. It does not include prebuilt containers or optional workers.
