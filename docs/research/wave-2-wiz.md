# WiZ firmware that rejects unsigned commands (R-125)

All sources read on 2026-12-27. Nothing here was tried on a real WiZ device: there is none yet.

## What happens

- On some newer firmware a command (`setPilot`) without a signature fails with `-32602 Invalid params`, while state
  reads and push keep working. The signature is an HMAC with a per-home key exported from the WiZ app.
  [pywizlight README](https://github.com/sbidy/pywizlight/blob/master/README.md),
  [pywizlight #213](https://github.com/sbidy/pywizlight/issues/213) (firmware 1.34.1, 1.38.0, 1.39.0 reported).
- A WiZ smart plug with the same error: [HA #189949](https://github.com/home-assistant/core/issues/189949), open;
  a commenter reports firmware 1.39.0. This is the plug type Archit plans to buy.

## Is there a fix in Home Assistant?

- **Not in a release.** 2026.12.3 (latest, 2026-12-19; [release](https://github.com/home-assistant/core/releases/tag/2026.12.3))
  pins pywizlight 0.6.7 and its WiZ integration passes no key ([source](https://github.com/home-assistant/core/tree/2026.12.3/homeassistant/components/wiz)).
- **pywizlight 0.6.7 can sign** ([PR #216](https://github.com/sbidy/pywizlight/pull/216), released 2026-11-04).
- Two Home Assistant pull requests add a "signing key" field, both **open, not merged**:
  [#194638](https://github.com/home-assistant/core/pull/194638) and [#199026](https://github.com/home-assistant/core/pull/199026).
  No release is promised. #199026 takes the hex `udp_signing_key` from the WiZ app's local integration export.

## Workaround without code

In the WiZ app: Settings, Security, turn on **Allow local** and choose **Allow all controls** (not "Only verified
controls"). The [HA WiZ page](https://www.home-assistant.io/integrations/wiz/) asks for this.
- Reported to work: [pywizlight #213](https://github.com/sbidy/pywizlight/issues/213) (firmware 1.38.0),
  [HA #183004](https://github.com/home-assistant/core/issues/183004) (1.39.0), [HA #177463](https://github.com/home-assistant/core/issues/177463).
- **Not reliable:** one user in #177463 says it did not help. **Not confirmed** that every firmware still honours the
  setting. Another says choosing "Only verified controls", saving, then "Allow all controls" again unstuck it.

## Other firmware problem

Bulbs on 1.39.1 stopped answering all local UDP after an off command until power was cycled
([pywizlight #222](https://github.com/sbidy/pywizlight/issues/222), open). The reporter says WiZ support expects 1.39.2
to fix it; not confirmed. Signing would not help with this.

## What Archit should check

Before buying:
1. Buy where it can be returned. The box does not show the firmware version (inference), so it cannot be checked first.
2. Know the risk: the plug and light may need the app setting above, and may still refuse commands.

After pairing, before the return window ends:
1. Note the firmware version in the WiZ app, and set Security as above.
2. Add it to Home Assistant by IP and turn it on and off **from Home Assistant** several times, then once an hour
   later (1.39.1 hangs some minutes after an off).
3. If every command fails while the state still shows: firmware needs signing. Choose between returning it, waiting
   for one of the pull requests to reach a release (then raise the pinned image), or a different brand. The design
   lists Tapo as a backup; its local control was not checked here.

Jarvis needs no code change for a signed device once Home Assistant supports the key (inference: it only talks to
Home Assistant). Until then it answers "Home Assistant could not turn on <name>" and never says done (passed with a
test service: the fake Home Assistant returning 500).

## Not confirmed

Which firmware the units on sale in India carry; whether the tube light model behaves like the bulbs and plugs in the
reports; whether WiZ will keep "Allow all controls"; when a pull request will be merged.
