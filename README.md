# Hive IPP Bridge

Hive IPP Bridge is an independent, unofficial Linux and Windows compatibility
client that submits local IPP print jobs to PaperCut Hive. It is not affiliated with,
endorsed by, or supported by PaperCut Software.

Developed and maintained by [Edge Case Software](https://edgecasesoftware.dev).

The Linux implementation uses a user-level CUPS queue and systemd service. The
Windows implementation uses the Windows Print Spooler, the Microsoft IPP Class
Driver, a LocalService runtime, and a credential-blind provisioning service.
Both platforms use the same independent enrollment and Hive job-submission
implementation.

The project code is released under the [MIT License](LICENSE). The license does not
grant rights to PaperCut trademarks, logos, extension code, or proprietary assets.

## Linux requirements

- Ubuntu 24.04 or another Linux distribution with Python 3.10 or later,
  systemd user services, CUPS (`lpadmin`, `lpstat`, and `lp`), and
  `ippeveprinter`.
- A user D-Bus session with `secret-tool` and an unlocked
  Secret Service-compatible keyring, such as GNOME Keyring or KDE's provider.
  Headless sessions must start a compatible keyring provider themselves.
- A running CUPS scheduler and access to configure a CUPS queue. Avahi and
  D-Bus must be available for `ippeveprinter`. Loopback port 8631 must be free.
- Network access to the PaperCut Hive services for your region, an existing
  Hive environment with a Find-Me printer, and a Classic Invitation for the
  user who will print. See
  [PaperCut's network requirements](https://www.papercut.com/help/manuals/pocket-hive/plan-and-get-started/system-requirements/).

The Linux setup targets a **single-user workstation**. The CUPS queue is
system-wide and forwards jobs to the signed-in user's bridge; it does not
isolate Hive identities on shared computers.

## Linux getting started

### 1. Install prerequisites

On an Ubuntu 24.04 desktop:

```bash
sudo apt update
sudo apt install git python3 cups cups-client cups-ipp-utils libsecret-tools gnome-keyring avahi-daemon
sudo systemctl enable --now cups.service avahi-daemon.service
```

On Fedora:

```bash
sudo dnf install git python3 cups cups-client cups-printerapp libsecret avahi
sudo systemctl enable --now cups.service avahi-daemon.service
```

Fedora provides `ippeveprinter` in `cups-printerapp`. Other distributions may
use different package names.

### 2. Get an invitation and install

Ask your Hive administrator for your own
[Classic Invitation setup link](#obtaining-the-papercut-hive-setup-link). Treat
the link as a credential: do not post it or share it with other users.

In the user's normal graphical session, clone the repository and run:

```bash
git clone https://github.com/MaxVonk/Hive-IPP-Bridge-Ubuntu.git
cd Hive-IPP-Bridge-Ubuntu
./install.sh
```

Run the installer **without `sudo`**, with the desktop keyring unlocked. Paste
the setup link when prompted. The installer places the command in
`~/.local/bin`, starts a user-level IPP service, and creates the CUPS queue
**Hive_IPP_Bridge**. CUPS queue creation may require administrator
authorization, depending on your CUPS and PolicyKit configuration.

### 3. Print and release a test job

Check the setup and submit a non-sensitive PDF, replacing the example path:

```bash
~/.local/bin/hive-ipp-bridge status
lpstat -v Hive_IPP_Bridge
lp -d Hive_IPP_Bridge -o media=iso_a4_210x297mm /path/to/test.pdf
```

Alternatively, print from an application to **Hive_IPP_Bridge**. At a Hive
Find-Me printer, authenticate as the enrolled user and release the job.
Confirm the output and paper size. A successful CUPS submission or Hive
acceptance alone does not confirm that the job was physically printed.

This bridge is unofficial; live operation depends on your Hive environment.
Test the desired paper sizes and printer options before deployment. The Linux
adapter supports IPP media collections with explicit dimensions and recognizes
the A4, Letter, Legal, and Ledger names. Other named sizes are rejected;
advanced finishing options are not passed through.

### Troubleshooting

```bash
~/.local/bin/hive-ipp-bridge status
systemctl --user status hive-ipp-bridge.service --no-pager
journalctl --user -u hive-ipp-bridge.service -n 100 --no-pager
lpstat -W not-completed -o
```

If setup cannot access the keyring, check that it is unlocked in the user's
session. If queue creation fails, check CUPS administration permissions rather
than running the installer as root. If enrollment fails, ask for a new
Classic Invitation. Remove credentials and invitation links from any logs
before sharing them.

## Linux command-line usage

```bash
~/.local/bin/hive-ipp-bridge setup
~/.local/bin/hive-ipp-bridge status
~/.local/bin/hive-ipp-bridge test document.pdf
~/.local/bin/hive-ipp-bridge uninstall
```

`setup` saves client credentials in a Secret Service-compatible desktop keyring,
starts a user-level IPP printer, and creates one idempotent CUPS queue. This is
not tied to a particular desktop environment: GNOME Keyring, KDE's Secret Service
provider, or another compatible provider can supply the keyring. On lightweight,
custom, or headless sessions, the user must install and start a compatible provider
on the user D-Bus session. Plaintext credential-file fallback is intentionally not
supported.

On first setup, the command prompts for the PaperCut Hive setup link, enrolls
with PaperCut, generates a unique client ID, and stores the resulting
credentials and regional cloud endpoint. Existing installations without a
saved region are prompted for a setup link to determine their region; this
does not re-enroll the user. Existing prototype installations can instead provide
`PAPERCUT_HIVE_JWT`, `PAPERCUT_HIVE_CLIENT_ID`, and `PAPERCUT_HIVE_ORG_ID`
together for migration, but still need a setup link to select the region.
Later setup runs do not need the link or variables.

`status` checks the credentials, region, user service, and CUPS queue. `test`
submits the specified PDF directly, bypassing CUPS, and reports whether PaperCut
Hive accepted it. `uninstall` removes the per-user service and queue while
preserving credentials by default; use
`~/.local/bin/hive-ipp-bridge uninstall --purge` to remove them as well.

To remove everything installed for the user, run:

```bash
~/.local/bin/hive-ipp-bridge uninstall --full
```

Full removal also deletes the installed Python files and the managed
`~/.local/bin/hive-ipp-bridge` launcher.

For upgrades from the working prototype, uninstall also recognizes the legacy
`PaperCut_Hive` queue and removes it only when it uses the expected bridge URI.

## Windows support

Windows 10 and Windows 11 x64 are supported. The packaged Windows application
does not require Python or pip on user workstations. See the complete
[Windows setup and user deployment guide](General/WINDOWS_SETUP.md) for
prerequisites, upgrades, verification, security details, and troubleshooting.

The Windows path is:

```text
Windows Print Spooler
  -> Microsoft IPP Class Driver
  -> private per-user http://127.0.0.1:8631/ipp/<route>/print
  -> Hive IPP Bridge Windows service
  -> the signed-in user's PaperCut Hive profile
```

The administrator installs the machine portion once. Each signed-in user then
enrolls without UAC and receives a separate SID-owned **Hive IPP Bridge
(user-id)** printer, private route, and DPAPI-protected PaperCut profile.

### Windows quick start

Build the deployment bundle on Windows:

```powershell
.\packaging\windows\build-installer.ps1
```

Copy these two resulting files together:

```text
dist\installer\HiveIPPBridge-Setup.exe
dist\installer\install-system.ps1
```

An administrator runs the system installation once:

```powershell
.\install-system.ps1
```

Then each user signs in and runs this normally, not as administrator:

```powershell
& "$env:ProgramFiles\Hive IPP Bridge\Install-User.ps1"
```

Each user needs their own PaperCut Hive Classic Invitation setup link.
For remote deployment tools such as PDQ Deploy running as the logged-on user,
pass the link as `-InviteLink "https://hive.papercut.com/setup-instructions?t=..."`
to `Install-User.ps1` instead of responding to the prompt.

### Windows verification

From the user's normal PowerShell session:

```powershell
& "$env:ProgramFiles\Hive IPP Bridge\HiveIPPBridge.exe" status
& "$env:ProgramFiles\Hive IPP Bridge\HiveIPPBridge.exe" test .\document.pdf
```

The machine has two automatic services. `HiveIPPBridge` runs as LocalService
and owns the encrypted multi-user vault and localhost IPP listener.
`HiveIPPBridgeProvisioner` is a credential-blind LocalSystem broker restricted
to managing verified per-user queues. PaperCut credentials never go to the
provisioner, printer URLs, command-line arguments, environment variables, or
logs.

### Windows removal

Remove only the signed-in user's queue and profile without UAC:

```powershell
& "$env:ProgramFiles\Hive IPP Bridge\Uninstall-User.ps1"
```

Remove the services, all managed queues, and installed files with one UAC
prompt while preserving encrypted profiles for reinstall:

```powershell
& "$env:ProgramFiles\Hive IPP Bridge\Uninstall-System.ps1"
```

Add `-PurgeUserData` to permanently remove all encrypted profiles as well.

### Windows build

The combined script requires 64-bit CPython 3.12 or newer and Inno Setup 7 x64
or Inno Setup 6. It runs tests, builds the PyInstaller onedir application under
`dist\HiveIPPBridge`, compiles `HiveIPPBridge-Setup.exe`, and places the system
install script beside it. PyInstaller is not a cross-compiler; build Windows
artifacts on Windows.

The project remains an independent interoperability implementation and must
not include PaperCut proprietary source, extensions, icons, certificates,
credentials, or captured network artifacts.

## Obtaining the PaperCut Hive setup link

During first-time setup, you will be prompted for a setup link. An administrator
sends this to the user via a Classic Invitation email from the PaperCut Hive
admin console:

1. Sign in to the PaperCut Hive admin console (for example,
   `https://hive.papercut.com` or your region's equivalent).
2. Go to **Edge Mesh** and click **Add Edge Nodes**.
3. Under "Let your users do the work", click **Invite a User**.
4. Select the **Email** tab and enter the user's email address.
5. Click **Customize user's email invitation**.
6. Change the **User invitation type** to **Send a Classic Invitation**.
7. Click **Send Invite**.

The user receives an email with a green **Get Started** button. Right-click the
button and copy the link. It looks like
`https://hive.papercut.com/setup-instructions?t=eyJ…`.

When running Linux `hive-ipp-bridge setup` or Windows `Install-User.ps1`, paste
the copied link at the prompt.

Each setup link is tied to a specific user. If enrollment fails or the link
expires, send a new Classic Invitation from the admin console and rerun the
platform's user setup command.

If you are not a PaperCut Hive administrator, ask your IT administrator to
send you a Classic Invitation email.

See [TRADEMARKS.md](TRADEMARKS.md) and [PROVENANCE.md](PROVENANCE.md) before
publishing or redistributing.
