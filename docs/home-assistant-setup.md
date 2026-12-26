# Setting up Home Assistant

Only needed for smart devices. Home Assistant runs next to Jarvis on a private Docker network; its page is on
`127.0.0.1:8123` of the ProBook only.

Tried with a throwaway Home Assistant and simulated WiZ devices, by API. The clicks below are **not tested by hand**,
and no real device has been used.

## 1. Start it

```bash
docker compose --profile smarthome up -d
```

Use the `--profile smarthome` option in later `up`, `down` and `logs` commands too.

## 2. First run

Open `http://127.0.0.1:8123` on the ProBook (from another computer, through your usual SSH tunnel:
`ssh -L 8123:127.0.0.1:8123 <probook>`). Create the owner account with a strong password and finish the questions.
Analytics can stay off.

## 3. The token for Jarvis

1. In Home Assistant open your profile (your name, bottom left), then **Security**.
2. Under **Long-lived access tokens** choose **Create token**, name it `jarvis`, and copy it. It is shown once.
3. Type it into `.env` in the Jarvis folder, after `JARVIS_HA_TOKEN=`. Never commit that file or send the token anywhere.
4. Recreate Jarvis so that it reads it: `docker compose --profile smarthome up -d`.

Use the owner account: Jarvis asks Home Assistant which devices are WiZ through a call only an administrator may make.

## 4. A WiZ device

1. Pair it in the WiZ app first. In the app open Settings, Security: turn on **Allow local** and choose
   **Allow all controls**. Read `docs/research/wave-2-wiz.md` before buying.
2. In your router, give the device a fixed IP address (a DHCP reservation).
3. In Home Assistant: **Settings, Devices & services, Add integration, WiZ**, and type that IP address. Leaving the
   box empty searches the network, which does not work from a private Docker network.
4. In Jarvis open **Devices**, pick it, type the name to say (for example `desk light`) and press **Add**.
5. Say or type "turn desk light on", "turn desk light off", "is desk light on".

If the address changes, remove the device in Home Assistant and add it again with the new one.

## Good to know

- Changes made with the wall switch or the WiZ app reach Home Assistant within about 15 seconds; asking
  "is ... on" asks the device at once.
- Home Assistant is limited to 1 GB of memory and shares 4 CPU cores with Jarvis. It used about 400 MB idle with two
  simulated devices; real use on the ProBook is not measured.

## What the container may do

It does not run privileged and does not use the host network. Its init runs as root, so it keeps six capabilities
(`CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `SETGID`, `SETUID`, `KILL`) and drops all others, with `no-new-privileges`. It has
no Bluetooth, USB or D-Bus access. One error at start, "Cannot watch for dhcp packets", is expected: that needs a
capability it is not given.

## Removing it

`docker compose --profile smarthome rm -sf homeassistant` stops and removes the container; its settings stay in the
volume `jarvis_homeassistant-config`. The daily Jarvis backup does not include that volume.
