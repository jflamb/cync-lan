# Control a light group with one command

The action targets an existing Cync mesh group through a local connection to
one of its lights. The bridge sends power, brightness and color together.
You can leave native group entities and experimental commands off.

## Install or upgrade

1. Back up Home Assistant, including the previous component, entry options
   and automations. Record the installed version. Keep a copy of any manual
   patches. Only one integration can own the `cync_lan` domain.
2. In HACS, add `https://github.com/jflamb/cync-lan` as a custom repository
   of type **Integration**. Download the tagged release and restart Home
   Assistant. Confirm the local bridge connects and the lights report state.
3. In Cync LAN, open **Configure → General settings** for that bridge.
   Enable combined group control. Verify group membership against the export
   before sending a command. The group address differs from a device ID.
4. Replace both example IDs below. Select the **Cync LAN Bridge** device and
   use the numeric group address from the export.

```yaml
action: cync_lan.set_group_combo
data:
  device_id: REPLACE_WITH_BRIDGE_DEVICE_ID
  group_id: 33059
  state: true
  brightness: 80
  cct: 24
```

Use brightness 1–100. An omitted level uses lit member reports and can
default to 100%. Specify either native white temperature (`cct` 0–100) or
`rgb: [255, 100, 10]`. Omit both to keep the current color.

```yaml
action: cync_lan.set_group_combo
data:
  device_id: REPLACE_WITH_BRIDGE_DEVICE_ID
  group_id: 33059
  state: false
```

Off uses mean brightness from available online reports. It requires at least
one usable report. Check every member after each call. A completed write
alone cannot confirm that all lights responded. Investigate partial results
before sending another command.

## Migrate or roll back

Replace calls to `cync_lan.experimental_set_group_combo` with the new name,
verify off and on, then disable experimental commands if no other calls
need them. Check the action again after restart. The old name requires the
experimental option and only works on builds that include it.

To revert, restore the previous component and matching options and automations
from backup, then restart and verify every member. For a previously tagged
build, use HACS to redownload that version. An unmodified upstream v2.15.1
install lacks both combined actions.

## Tested behavior

Five undercabinet bars visibly switched off together and on together with
the combined transport using cync-lan 0.16.2. The lowest white endpoint
was also exercised at 1% and 2000 K. Other models and firmware may behave
differently. The packet tests compare the inner command with pycync 0.6.1,
including delimiter escaping. The local session supplies the outer frame.
