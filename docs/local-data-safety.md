# Local data protection and manual recovery

This document describes the owner-approved local file policy. LoanSim keeps its
SQLite history, immutable CSV imports, scenario templates, and report exports
offline. The files are not encrypted; an account with sufficient operating-system
privileges or a person with physical access to an unlocked session can still read
them. Keep copies in a trusted location and use operating-system disk encryption
where needed.

## File access

On POSIX systems, a new database is created with mode `0600` before SQLite writes
to it. Opening an existing database tightens it to `0600` before migrations or
reads. A new application data directory is created with mode `0700`; an existing
custom directory keeps its own mode. PDF/XLSX exports use private sibling
temporary files. Backup and restore work on SQLite copies in an owner-only
staging directory, then copy finished bytes into a private sibling temporary file
for publication. An existing export is replaced only after the existing UI
confirmation. Symlink database paths are rejected.

On Windows, the application checks that a database or output file belongs to the
current user, replaces its DACL with a protected full-access entry for that owner,
and fails if the ACL cannot be applied. A file or private directory just created
by LoanSim is assigned to the current user if the process token gave it a group
as its default owner. An existing file or directory owned by someone else is
refused rather than claimed. `os.chmod` does not provide equivalent Windows ACL
protection. For the normal application location, including a custom
`LOANSIM_DATA_DIR`, the active database is kept in an owner-only
`LoanSim-private/` subdirectory. Its inherited ACL also protects SQLite's
sibling transaction journal. The journal has an unprotected DACL with one
inherited access-allowed ACE granting the current user full access. SQLite
creates the journal with the token's default owner, whose SID can differ from
the ACE's user SID. That owner retains the Windows right to change the DACL.
Administrators are outside this protection boundary. LoanSim directly protects
its own files and directories with one explicit full-access ACE for the current
user, who must also own the object. The configured root directory itself is not
changed. An explicitly injected database path used by tests or other callers
must be placed in a private directory by that caller.

If an older `history.sqlite3` exists directly under the configured root, the
application restricts that file, refuses migration while a legacy SQLite
sidecar exists, creates and validates a consistent copy in `LoanSim-private/`,
and renames the old file to `history-before-private-migration-<time>-<id>.sqlite3`.
The old file remains as a private safety copy. A private marker records the
source digest so an interrupted migration can resume only if the legacy file
has not changed. An ambiguous pre-existing private database is refused instead
of silently replacing either copy. Migration runs in a worker before history
is loaded.

## Manual copy

Use the Data menu's database-copy action and choose a new `.sqlite3` path. The
existing destination is never overwritten. The worker uses SQLite's online backup
API to capture a consistent database, checks SQLite integrity and the LoanSim
schema, flushes the private copy, then publishes it. A copy includes saved
scenarios, templates, imported CSV versions, groups, labels, and named comparison
sets. It does not include unsaved form entries or externally stored reports.

## Restore

Use the Data menu's restore action. The worker first checks SQLite integrity,
supported schema version, required LoanSim table, migrations, and stored records
on a disposable private copy. The selected file is not modified. Only after that
check does the GUI ask whether to replace the live database and discard unsaved
form entries. A refusal leaves the current database untouched. The selected
restore file itself must be a standalone regular file, not a symlink. A regular
file reached through a symlinked parent directory is permitted. A selected
source with a `-journal`, `-wal`, or `-shm` sidecar is refused before confirmation
and rechecked before replacement. The file chooser returns the selected link
path without resolving it first. The worker checks file identity when opening
the source, copies bytes through that open handle into private staging, and
validates SQLite only on the staged copy. Later path switches cannot redirect
that copy to a different file. Validation binds the source file identity and
SHA-256 of its bytes to SHA-256 of the consistent SQLite snapshot. Restore
checks this fingerprint, including for a byte-identical replacement file,
rechecks source identity and content, and refuses a changed source before making
a safety copy. A final source and sidecar check precedes replacement; another
process can still change a filesystem path after this check, but cannot change
the already validated replacement bytes.

After confirmation, the worker rechecks the source, makes a unique private copy
of the current database named `history-before-restore-<time>-<id>.sqlite3`, and
replaces the live file atomically. If the replacement fails, the current database
and safety copy remain. A SQLite journal, WAL, or shared-memory sidecar beside
the active database also blocks replacement; these files may contain recovery
state and must not be silently paired with another database. On success, the
application closes and must be started again before using restored records. No
automatic copy schedule, cloud sync, password, or encryption is provided.

SQLite's [online backup API](https://www.sqlite.org/backup.html) supplies the
consistent copy. SQLite's [journal documentation](https://www.sqlite.org/fileformat.html)
explains why live sidecars cannot be moved or discarded with the main file.
