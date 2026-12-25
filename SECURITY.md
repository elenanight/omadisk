# Security Policy

omadisk runs privileged disk operations through a helper, so
security reports matter here.

## Reporting a vulnerability

Please report privately, not in a public issue:

- Use GitHub's private vulnerability reporting on this repo
  (Security tab -> Report a vulnerability), or
- email echo8@muse.ai

Include what you found, how to reproduce it, and what it could
do. You will get a reply; please give a reasonable window to fix
before public disclosure.

## Supported versions

Only the latest release is supported. Fixes land there first.

## Design notes

- The GUI never runs as root. Privileged work goes through one
  helper session, authorized once per queue run.
- LUKS passphrases go straight to udisks2. They are never
  stored, logged, or placed on a command line.
- System volumes refuse destructive actions in plain words.
- fstab edits are backed up before every write.
- Drive serials and partition UUIDs are read fresh from the
  system into memory and shown in the details view. omadisk
  keeps no database, log, or config copy of them. The one
  place a UUID is written is
  /etc/fstab (with its backup), only when you ask for a
  permanent mount. Helper plans travel over stdin, never on
  a command line.
- One network call exists: on GUI startup, and when you run
  `omadisk update`, omadisk asks GitHub for the latest
  release record (api.github.com, plain GET, version string in
  the User-Agent). No telemetry, no identifiers, nothing about
  the machine or its drives. Offline, it stays silent. Upgrading
  only happens when you click Upgrade and confirm; the first-run
  helper install likewise waits for your approval and one pkexec
  authorization.
