# Development installation and recovery

These procedures apply to the current [development launcher](../tools/launcher/START-HERE.md). The public alpha predates them. No package is signed or notarized. Use example data on a trusted local Docker engine. Check the publisher, source revision and archive digest independently before executing anything.

## Install side by side

1. Keep the previous archive, its checksum and its extracted directory. Extract the complete new ZIP beside it in a fresh directory. Use a private directory for backups on a separate device. Preserve source bytes and permissions.
2. Run `./mechspc --version`, `./mechspc verify` and `./mechspc check`. On Windows substitute `.\mechspc.exe`. The first two commands need no Docker. The launcher embeds the SHA-256 of a manifest tied to the source and platform. It checks the bundled guides, license, revision and workbench file list before running Compose. Additional files, edits, symlinks or partial extraction can prevent startup. Use a separate checkout for development, optional environments and generated files.
3. Preserve the deployment's settings and Docker context. Restore `DB_PASSWORD` and any access configuration from the existing secure store. The launcher disables automatic Compose environment files. To enable [access policy](ACCESS.md) use the absolute `MECHSPC_ACCESS_DIR` on every invocation. Verify effective permissions after switching versions. Do not run multiple builds on port 3810.
4. For a clean installation, run `./mechspc start`. Check [health](http://127.0.0.1:3810/api/health) and [radio](http://127.0.0.1:3810/api/radio/health). For upgrades, back up first.

The manifest can detect a mismatch between the launcher and its files. It cannot authenticate an unsigned replacement executable or guarantee image provenance. Do not allow concurrent file edits. Inventory the container images, Docker version and host before a migration.

## Back up a quiet development database

Stop edits, imports, other clients and any process writing to the database. Leave the bundled PostgreSQL 17 service running. The launcher targets its own Compose project. Check `status` before creating a backup. Supply a **new** path outside the installation whose parent exists and is private.

```sh
./mechspc backup /private/backup-01
./mechspc verify-backup /private/backup-01 "$MANIFEST_DIGEST"
./mechspc restore-check /private/backup-01 "$MANIFEST_DIGEST"
```

For the last two commands use the exact SHA-256 printed by the first command, kept independently from the files. The backup holds `database.dump` and `backup.json`. Protect them as sensitive, unencrypted data. A failed or interrupted directory is incomplete. Use a different directory on retry. The metadata records the launcher revision, creation time, dump size and digest and a hash of ordered source rows. Running a newer backup tool alongside an older database does not change the older deployment's source version. Record that version separately.

The launcher compares repeatable-read snapshots of missions, revisions, library versions, material decisions and arithmetic decisions before and after the dump. Active writers still need to be stopped. Other databases, external calibrations, local recordings, browser storage, downloaded files, credentials, access policies and volume-level settings require separate backups. Keep and verify those too.

## Test recovery and roll back

Only restore trusted database dumps. [PostgreSQL warns](https://www.postgresql.org/docs/17/app-pgrestore.html) that restoration can run code selected by the source database administrator. Keep backup files immutable during verification and use an isolated Docker engine for sensitive rehearsals.

`verify-backup` checks the pinned metadata and dump bytes locally. `restore-check` then imports into a new PostgreSQL container with [networking disabled](https://docs.docker.com/engine/network/drivers/none/), without host ports or application mounts. It compares all five tables against the saved fingerprint, stops that container and discards its anonymous data. On success, retain the JSON receipt from standard output with the exact backup manifest. Check the exit code as well as the receipt. It may need Docker to obtain the PostgreSQL image. Check for interrupted containers and volumes on a failed host.

After a successful rehearsal, stop the prior build, run the new one and compare representative records and access rights. Keep old and new writes separate during rollback. For a fresh copy of the **pre-upgrade** data, stop the current installation and run the following with the verified backup.

```sh
./mechspc restore-copy /private/backup-01 "$MANIFEST_DIGEST"
```

This command creates a new randomly named volume and prints its name after a successful comparison. Quarantine failed volumes. Select the returned name as `MECHSPC_RESTORED_VOLUME` for every subsequent launcher command that should use this copy. The launcher selects a separate Compose project and [external volume](https://docs.docker.com/reference/compose-file/volumes/#external). Use a compatible version. Check `status`, start, verify all required records and test access. Stop the copy before unsetting the variable. The original project remains available with its own data. An older launcher without this option cannot select the copy. Never point an old schema at changed production data without a tested migration plan.

## Rehearsal scope

[Development CI](../.github/workflows/launchers.yml) packages all four targets, verifies each ZIP on its platform, changes an extracted Compose file to test refusal, then restores the original bytes. Linux additionally starts [the prior source](https://github.com/mcesamet/mechspc/commit/08f16f28acac77be869c95252fbbe0a71d9efe4a), creates a record in each table via the API, exercises isolated restoration, switches to the package, adds a mission, tests the separate recovery volume and checks the prior source against the original data. The earlier revision shares this schema. Future schema changes need their own migration and rollback tests. Physical hosts, other Docker versions, signing, notarization, private deployment recovery and independent release review remain open.
