package main

import (
	"bytes"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"
)

var sourceTree string

// Keep the same table order as the independent SQL recovery check in materials.yml.
// A read-only repeatable snapshot and explicit text ordering avoid inter-table drift.
const rowsSQL = `BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL extra_float_digits = 3;
SELECT 'missions ' || row_to_json(t)::text FROM public.missions t ORDER BY id COLLATE "C";
SELECT 'revisions ' || row_to_json(t)::text FROM public.revisions t ORDER BY id COLLATE "C";
SELECT 'material_versions ' || row_to_json(t)::text FROM public.material_versions t ORDER BY id COLLATE "C";
SELECT 'source_reviews ' || row_to_json(t)::text FROM public.source_reviews t ORDER BY seq;
SELECT 'calculation_reviews ' || row_to_json(t)::text FROM public.calculation_reviews t ORDER BY evidence COLLATE "C",version;
COMMIT;`

type backupInfo struct {
	Format     string `json:"format"`
	Revision   string `json:"launcher_revision"`
	Created    string `json:"created_utc"`
	Postgres   int    `json:"postgres_major"`
	DumpBytes  int64  `json:"bytes"`
	DumpSHA256 string `json:"dump_sha256"`
	RowsSHA256 string `json:"rows_sha256"`
}

type backupReader struct {
	info backupInfo
	dump *os.File
}

var digestPattern = regexp.MustCompile("^[a-f0-9]{64}$")
var commitPattern = regexp.MustCompile("^[a-f0-9]{40}$")

func (d dockerCLI) rows(prefix []string) (string, error) {
	cmd := d.cmd(append(prefix, "psql", "-X", "-qAt", "-U", "mechspc", "-d", "mechspc", "-v", "ON_ERROR_STOP=1", "-c", rowsSQL)...)
	h := sha256.New()
	cmd.Stdout = h
	if err := cmd.Run(); err != nil {
		return "", fmt.Errorf("cannot fingerprint the five application tables: %w", err)
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

func writeExclusive(path string, produce func(io.Writer) error) error {
	file, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		return err
	}
	err = produce(file)
	if err == nil {
		err = file.Sync()
	}
	return errors.Join(err, file.Close())
}

func (d dockerCLI) backup(prefix []string, dest string) error {
	version, err := d.cmd(append(prefix, "psql", "-XAt", "-U", "mechspc", "-d", "mechspc", "-c", "SHOW server_version_num")...).Output()
	if err != nil || !regexp.MustCompile("^17[0-9]{4}$").MatchString(strings.TrimSpace(string(version))) {
		return errors.New("start the bundled PostgreSQL 17 database first")
	}
	before, err := d.rows(prefix)
	if err != nil {
		return err
	}
	if err := os.Mkdir(dest, 0700); err != nil {
		return err
	}
	file := filepath.Join(dest, "database.dump")
	err = writeExclusive(file, func(w io.Writer) error {
		cmd := d.cmd(append(prefix, "pg_dump", "-U", "mechspc", "-Fc", "--no-owner", "--no-privileges", "mechspc")...)
		cmd.Stdout = w
		return cmd.Run()
	})
	if err != nil {
		return fmt.Errorf("incomplete backup: %w", err)
	}
	after, err := d.rows(prefix)
	if err != nil || before != after {
		return errors.New("unstable source; stop writers and use a fresh destination")
	}
	input, err := plainFile(file)
	if err != nil {
		return err
	}
	digest, n, err := fileHash(input)
	input.Close()
	if err != nil || n == 0 {
		return errors.New("cannot read completed backup")
	}
	info := backupInfo{"mechspc.postgres/1", revision, time.Now().UTC().Format(time.RFC3339), 17, n, digest, before}
	data, err := json.Marshal(info)
	if err != nil {
		return err
	}
	err = writeExclusive(filepath.Join(dest, "backup.json"), func(w io.Writer) error {
		_, err := io.Copy(w, bytes.NewReader(data))
		return err
	})
	if err != nil {
		return err
	}
	fmt.Println("Backup manifest SHA-256", checksum(data))
	return nil
}

func openBackup(dir, pin string) (*backupReader, error) {
	data, err := pinned(filepath.Join(dir, "backup.json"), pin)
	if err != nil {
		return nil, err
	}
	var info backupInfo
	if json.Unmarshal(data, &info) != nil || info.Format != "mechspc.postgres/1" || info.Postgres != 17 ||
		!commitPattern.MatchString(info.Revision) || !digestPattern.MatchString(info.RowsSHA256) || info.DumpBytes <= 0 {
		return nil, errors.New("invalid backup metadata")
	}
	canonical, err := json.Marshal(info)
	if err != nil || !bytes.Equal(canonical, data) {
		return nil, errors.New("unexpected backup metadata")
	}
	if _, err := time.Parse(time.RFC3339, info.Created); err != nil {
		return nil, errors.New("invalid backup date")
	}
	dump, err := plainFile(filepath.Join(dir, "database.dump"))
	if err != nil {
		return nil, err
	}
	got, n, err := fileHash(dump)
	if err != nil || n != info.DumpBytes || got != info.DumpSHA256 {
		dump.Close()
		return nil, errors.New("backup size or digest mismatch")
	}
	if _, err := dump.Seek(0, io.SeekStart); err != nil {
		dump.Close()
		return nil, err
	}
	return &backupReader{info, dump}, nil
}

func recoveryArgs(name string, keep bool) []string {
	args := []string{"run", "--rm", "--detach", "--network", "none", "--name", name, "--platform", "linux/amd64",
		"-e", "POSTGRES_USER=mechspc", "-e", "POSTGRES_DB=mechspc", "-e", "POSTGRES_PASSWORD"}
	if keep {
		args = append(args, "--mount", "type=volume,source="+name+",target=/var/lib/postgresql/data")
	}
	return append(args, "postgres:17-alpine")
}

func (d dockerCLI) restore(dir, pin string, keep bool) (returned error) {
	b, err := openBackup(dir, pin)
	if err != nil {
		return err
	}
	defer b.dump.Close()
	var random [16]byte
	if _, err := rand.Read(random[:]); err != nil {
		return err
	}
	name := "mechspc-recovery-" + hex.EncodeToString(random[:])
	cmd := d.cmd(recoveryArgs(name, keep)...)
	password := os.Getenv("DB_PASSWORD")
	if password == "" {
		password = "local-dev"
	}
	cmd.Env = append(cmd.Env, "POSTGRES_PASSWORD="+password)
	// Only an ID returned by our successful run can reach stop.
	raw, err := cmd.Output()
	id := strings.TrimSpace(string(raw))
	if err != nil || !digestPattern.MatchString(id) {
		return errors.New("cannot start isolated recovery database")
	}
	defer func() {
		if err := d.cmd("stop", id).Run(); err != nil {
			returned = errors.Join(returned, fmt.Errorf("check recovery container %s: %w", name, err))
		}
		if keep && returned != nil {
			fmt.Fprintln(os.Stderr, "Quarantine incomplete recovery volume", name)
		}
		if keep && returned == nil {
			fmt.Println("Verified recovery volume", name)
		}
	}()
	deadline := time.Now().Add(90 * time.Second)
	// The temporary init server uses a Unix socket only. Wait for the final server's TCP listener.
	for d.cmd("exec", id, "pg_isready", "-h", "127.0.0.1", "-U", "mechspc", "-d", "mechspc").Run() != nil {
		if time.Now().After(deadline) {
			return errors.New("recovery database not ready")
		}
		time.Sleep(time.Second)
	}
	cmd = d.cmd("exec", "-i", id, "pg_restore", "--single-transaction", "--exit-on-error", "--no-owner", "--no-privileges",
		"-U", "mechspc", "-d", "mechspc")
	cmd.Stdin = b.dump
	if err := cmd.Run(); err != nil {
		return fmt.Errorf("isolated restore failed: %w", err)
	}
	after, err := d.rows([]string{"exec", id})
	if err != nil || after != b.info.RowsSHA256 {
		return errors.New("restored rows differ from the source snapshot")
	}
	if !keep {
		// The receipt describes this recovery process. The backup may come from an older installation.
		return json.NewEncoder(os.Stdout).Encode(map[string]any{
			"format":        "mechspc.restored-rows/1",
			"source":        map[string]string{"commit": revision, "tree": sourceTree},
			"backup_sha256": pin, "restored_rows_sha256": after, "deployment": "isolated-copy",
		})
	}
	fmt.Println("Restored and compared five tables for", b.info.Revision)
	return nil
}
