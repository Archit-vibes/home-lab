# Putting Jarvis on the ProBook

Debian 13 on the ProBook, done over SSH. Work top to bottom. `<...>` is something you fill in.
None of this has been run on the ProBook yet.

## Every sudo command, to approve before running

| # | Command | What it does |
|---|---|---|
| S1 | `sudo apt remove $(dpkg --get-selections docker.io docker-compose docker-doc docker-buildx podman-docker containerd runc \| cut -f1)` | Removes Debian's own Docker packages, which clash (skip if `dpkg -l docker.io` shows none) |
| S2 | `sudo apt update` | Refreshes the package list (again after S6 and S12) |
| S3 | `sudo apt install ca-certificates curl git restic` | Tools for the steps below; restic makes the encrypted backup |
| S4 | `sudo install -m 0755 -d /etc/apt/keyrings` | Makes the folder for Docker's signing key |
| S5 | `sudo curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc` then `sudo chmod a+r /etc/apt/keyrings/docker.asc` | Saves Docker's signing key, readable by apt |
| S6 | `sudo tee /etc/apt/sources.list.d/docker.sources` (block in step 1) | Adds Docker's package source |
| S7 | `sudo apt install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin` | Installs Docker; it starts at boot by itself |
| S8 | `sudo usermod -aG docker $USER` | Lets you run Docker without sudo. **This is as powerful as root** |
| S9 | `sudo mkdir -p --mode=0755 /usr/share/keyrings` | Makes the folder for Tailscale's key |
| S10 | `curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.noarmor.gpg \| sudo tee /usr/share/keyrings/tailscale-archive-keyring.gpg >/dev/null` | Saves Tailscale's signing key |
| S11 | `curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.tailscale-keyring.list \| sudo tee /etc/apt/sources.list.d/tailscale.list` | Adds Tailscale's package source |
| S12 | `sudo apt install tailscale` | Installs Tailscale; it starts at boot by itself |
| S13 | `sudo tailscale up --operator=$USER` | Joins your tailnet (opens a sign-in link) and lets you run `tailscale serve` without sudo |
| S14 | `sudo mkdir -p /etc/systemd/logind.conf.d` then `printf '[Login]\nHandleLidSwitch=ignore\nHandleLidSwitchExternalPower=ignore\n' \| sudo tee /etc/systemd/logind.conf.d/jarvis-lid.conf` | Closing the lid does nothing (undo: delete the file) |
| S15 | `sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target` | The machine never sleeps, also not from an idle login screen (undo: `unmask`) |
| S16 | `sudo loginctl enable-linger $USER` | Your daily backup timer runs without you logged in (undo: `disable-linger`) |

With S14 and S15 it also stays awake on battery, so leave it plugged in. A reboot (needed once, for S14) is
`sudo systemctl reboot` (S17).

## 1. Docker

Run S1 to S5 (S2 before S3), then S6:

```bash
sudo tee /etc/apt/sources.list.d/docker.sources <<EOF2
Types: deb
URIs: https://download.docker.com/linux/debian
Suites: $(. /etc/os-release && echo "$VERSION_CODENAME")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF2
```

Then S2, S7, S8. Log out and in again, and check: `docker run --rm hello-world`.
([Docker's Debian page](https://docs.docker.com/engine/install/debian/))

## 2. Tailscale

S9 to S11, S2, S12, S13. In the Tailscale admin console, under DNS, turn on MagicDNS and HTTPS certificates.
The certificate puts the machine's and tailnet's names in a public log, so give the machine a dull name.
Install Tailscale on the iPhone and laptop with the same account.
([Tailscale's Debian packages](https://pkgs.tailscale.com/stable/#debian-trixie))

## 3. Stay awake

S14, S15, then S17. Do not open any router port, and never use `tailscale funnel`.

## 4. The code and `.env`

```bash
git clone <repository-url> ~/jarvis
cd ~/jarvis
cp .env.example .env
chmod 600 .env
tailscale status --json | grep -m1 DNSName    # your address, without the final dot
nano .env
```

In `.env` set `JARVIS_SITE_ORIGIN=https://<machine>.<tailnet>.ts.net` (no slash at the end). Without it the page
is refused over Tailscale. For smart home also add the line `COMPOSE_PROFILES=smarthome`
([home-assistant-setup.md](home-assistant-setup.md)). Google: [google-setup.md](google-setup.md).

## 5. First deploy, models, PIN

```bash
./deploy.sh                                              # slow the first time on a hard disk
docker compose run --rm jarvis python -m core.voice.fetch
docker compose run --rm jarvis python -m core.auth.fetch
docker compose restart jarvis
docker compose exec jarvis python -m core.auth.set_pin   # asks twice; at least 6 digits
```

## 6. Open it to your devices

```bash
tailscale serve --bg 8000
tailscale serve status        # must say "tailnet only"
```

It stays on after a reboot. Open `https://<machine>.<tailnet>.ts.net` on the iPhone and laptop, unlock with the
PIN, then enrol face and voice in the set-up screen. To turn it off: `tailscale serve --https=443 off`.

Reboot once (S17) and check that the page answers with nobody logged in. If the disk is encrypted, it waits for
its passphrase at every boot.

## Updating

```bash
cd ~/jarvis && ./deploy.sh
```

It copies the database, pulls (fast-forward only), builds, restarts and waits for the health check. If that fails
it puts the previous code and image back, and restores the database copy if the new version had changed the
database's structure; the newer database is kept as `backups/replaced-...` in the data volume. Exit code 0:
updated. 1: not updated, the old version runs (or nothing was changed). 2: both fail, look at
`docker compose logs jarvis`. History is in `logs/deploy.log`.

To go back by hand to an older version that is otherwise healthy: `git revert` the bad commit where you write
code, push, and run `./deploy.sh`.

## Backup to another device

The app makes its own copy daily inside its volume. This adds an encrypted copy elsewhere, with
[restic](https://restic.readthedocs.io/). The other device needs Tailscale, an SSH server with SFTP, and to be on
now and then.

1. A key so no password is asked: `ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519` (skip if you have one),
   then `ssh-copy-id <user>@<device>`. On a Windows device, add the public key to `authorized_keys` by hand.
   Check: `ssh <user>@<device> exit`.
2. Add a line to `.env`: `JARVIS_BACKUP_TARGET=sftp:<user>@<device>:jarvis-backup`
3. `./offsite.sh init`, then `./offsite.sh` and `./offsite.sh list`.
4. **Copy `~/.config/jarvis/backup.key` to your password manager.** If the ProBook's disk dies and that key only
   lived there, the copies can never be opened.
5. Daily at 04:00 (S16 first):

```bash
mkdir -p ~/.config/systemd/user
cp ~/jarvis/deploy/jarvis-offsite.* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now jarvis-offsite.timer
systemctl --user list-timers jarvis-offsite.timer
```

A failed run shows in `systemctl --user status jarvis-offsite`; nothing else tells you, so look now and then.
Old copies are not removed (the database is small).

The copy holds notes, history, commands, face and voice numbers and the PIN hash. It does not hold `.env` or the
Google sign-in: type those in again on a new machine.

**Restore:** `./offsite.sh restore` (newest) or `./offsite.sh restore <ID from list>`. It asks before replacing,
and keeps the current database in `backups/`. On a new machine: do steps 1 to 5, put the saved key back at
`~/.config/jarvis/backup.key`, then restore (no `init`).
