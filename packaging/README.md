# Packaging notes

Install org.omadisk.policy to /usr/share/polkit-1/actions/ and
omadisk-helper to /usr/lib/omadisk/omadisk-helper (with the omadisk
package beside it). The polkit action is auth_admin_keep: one
password when the queue starts, and queued helper jobs reuse that
authorization instead of prompting per job.

The app also offers this install itself on first run (one pkexec
authorization, same destinations, package copied beside the helper
so the system python can import omadisk.helper). Declining is
remembered; the top-bar menu installs it later.
