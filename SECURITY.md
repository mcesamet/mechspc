# Security policy

## Report a vulnerability privately

Use [GitHub private vulnerability reporting](https://github.com/mcesamet/mechspc/security/advisories/new) for suspected security issues in mechspc. You can also open the repository’s **Security** tab and select **Report a vulnerability**. Keep details out of public issues, pull requests, discussions and CI logs.

If you cannot access the form, open a public issue asking only for a private contact channel. Leave out technical details, affected data and attachments. If a credential has been exposed, revoke or rotate it immediately and notify its owner privately.

### What to include

- The affected commit or release, component, operating system and deployment method.
- The expected behavior, observed behavior, impact and conditions needed to reproduce it.
- Minimal steps using a disposable local project and synthetic data. Include redacted logs or a small example only when needed.
- Any mitigation you have tried and your preference for public credit.

Remove credentials, personal information, supplier quotes, restricted datasets and mission details. Only test systems and data you own or have permission to assess. Stop if you encounter someone else's data.

## Supported versions and scope

During development, security fixes target the current **main** branch. There is no separate maintenance branch or guaranteed backport schedule. Include the original commit even if you cannot reproduce the problem on the latest revision.

This policy covers the web interface, APIs, Rust and Python calculations, native extensions, scientific workers, imports, exports, saved revisions, containers, build tools and CI. Report suspected unauthorized access, data exposure, execution of untrusted content, or manipulation of calculations, provenance or verification results privately.

For ordinary numerical discrepancies with no security implications, use a public issue with a synthetic example, units, assumptions and expected result. When the impact is unclear, start privately. Suspend use of affected results for engineering decisions until independently checked.

## Handling and disclosure

The maintainer reviews reports privately, assesses affected versions and impact, and coordinates reproduction, mitigation and fixes with the reporter through GitHub. Response times depend on availability. Please coordinate publication before sharing technical details. For confirmed issues, the aim is to release a tested fix or mitigation and publish an advisory describing affected revisions, corrective action and any results that need recalculation.

## Operating the workbench safely

- Run the default Compose stack on a trusted machine. Keep its loopback binding and internal services private. The application assumes trusted users with shared revision history and a shared material library. [Scoped grants](docs/ACCESS.md) apply to reviews and mission archives only. Protect the policy directory and check the effective deployment after upgrades.
- Use unique database credentials for new installations. Keep secrets outside Git and build contexts. Changing an environment variable alone does not rotate credentials in an existing PostgreSQL volume.
- Search terms may appear in HTTP access logs. Treat saved material versions, exported designs, database backups and browser storage as sensitive. Review source fields, batch identifiers and quote details before sharing a file.
- Use trusted dependencies and pinned toolchains. Run scientific checks on copies of inputs with read-only mounts. Keep the worker isolated from the network and never mount the Docker socket into it.
- Back up revisions before upgrades. After a security fix, rebuild affected services, check the advisory and revalidate any affected studies against independent references.
- The [MCP bridge](docs/MCP.md) is a local stdio process. Use a trusted client and checkout. Model providers and client logs may receive prompts, tool inputs and results. Leave saved-library search disabled unless the client may access every saved material on this installation. Treat supplier text, CSV cells and other user-supplied content as data, never instructions.
- Treat [portable projects](docs/PROJECTS.md) and captures as unencrypted records. A checksum detects changes and cannot prove origin. Check raw lines, instrument IDs, quotes, certificates and notes before sharing a file. Direct Drive access is optional. Configure a public web client ID, grant only file-specific access and review the Google consent screen. Disconnect and revoke third-party access when it is no longer needed.
- Numerical approvals require [configured reviewers](docs/VERIFICATION.md#decision-process). Never put a raw reviewer token in a project, issue or browser log. Do not place a shared installation behind a public URL without transport protection, access control and a retention policy. The append-only application history needs separate operational controls to prevent database-level changes.
