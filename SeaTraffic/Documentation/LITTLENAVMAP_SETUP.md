# Optional Little Navmap integration for SeaTraffic

## Current accepted configuration

SeaTraffic and SeaTraffic Route Studio remain at **v3.5**. SeaTraffic v3.5.1 is
a distribution-only update: it does not change either program. The optional
connector is released and maintained independently.

| Component | Tested version |
| --- | --- |
| X-Plane | X-Plane 12, Linux x86-64 |
| SeaTraffic / Route Studio | v3.5 (v3.5.1 distribution) |
| Little Navmap | 3.2.5, official unmodified application |
| Little Navconnect | 3.2.5, official unmodified application |
| Little Xpconnect | 1.4.5-r1, SeaTraffic-modified build |
| aTools | v4.2.5, pinned upstream dependency |
| Build workstation | Debian 13, Qt 6.8.2, x86-64 |

All 14 SeaTraffic vessel categories are supported. Direct and localhost network
connections, user and AI aircraft, vessel movement, headings and information
dialogues, military vessel visibility and absence of the outdated connector warning
were runtime-tested. SeaTraffic itself does not require Little Navmap or this
connector. Other platforms or future releases are not automatically validated.

## Download

- [SeaTraffic Little Xpconnect 1.4.5-r1 — Linux x86-64 ZIP](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/connector-1.4.5-r1/SeaTraffic-LittleXpconnect-1.4.5-r1-Linux-x86_64.zip)
- [Corresponding source archive](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/connector-1.4.5-r1/SeaTraffic-LittleXpconnect-1.4.5-r1-Source.tar.gz)
- [SHA-256 checksums](https://github.com/kartingkid/SeaTraffic-XP12/releases/download/connector-1.4.5-r1/SHA256SUMS.txt)
- [Connector release and release notes](https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/connector-1.4.5-r1)

The current GitHub Code ZIP includes the ready-to-install connector in its
`Little Xpconnect/` folder. The previous connector assets remain in the earlier
SeaTraffic release pages for historical recovery; use the independent connector
release for the current configuration. Neither standard Little Navmap nor
standard Little Navconnect is bundled or modified.

## Install or upgrade

1. Install SeaTraffic normally and install the official Little Navmap 3.2.5
   application separately. Little Navconnect is optional for network connections.
2. Close X-Plane and the navigation applications; back up any existing
   `Little Xpconnect` plugin directory.
3. Extract the Linux connector ZIP. Copy the complete supplied
   `Little Xpconnect` folder into `X-Plane 12/Resources/plugins/`.
4. Verify the path is
   `X-Plane 12/Resources/plugins/Little Xpconnect/64/lin.xpl`.
   Keep exactly one installed Little Xpconnect plugin and avoid an extra nested folder.
5. Start X-Plane and confirm SeaTraffic and Little Xpconnect 1.4.5 load normally.
   Start Little Navmap and connect to the simulator.

**Do not use Little Navmap's stock automatic Little Xpconnect installer to
replace this modified connector.** The standard upstream connector does not
contain SeaTraffic's custom integration. Retain the previous working plugin
until the replacement passes the runtime checks.

## Connect and verify

For a same-computer direct connection, select the local X-Plane connection in
Little Navmap's simulator connection dialogue; no Little Navconnect is required.
The status should indicate Connected (XP).

For a network connection, start X-Plane first, start Little Navconnect 3.2.5 and
wait until its log says **Connected to simulator.** Then open Little Navmap,
select its remote/network connection and connect to localhost (or the
simulator computer's address for an actual remote installation).

Enable the appropriate AI aircraft and ship traffic fetching/display options.
Confirm that user aircraft, AI aircraft and moving SeaTraffic vessels are
visible in Little Navmap, with headings and vessel information updating.
A Connected status on its own does not prove simulator data is arriving.

Little Navmap uses its standard boat symbols. SeaTraffic's shared map symbol
atlas and heading-aware coloured icons apply to the X-Plane map; standalone
Little Navmap permanent vessel labels are not part of this integration.

## Troubleshooting

- **Ships missing, aircraft visible:** confirm the SeaTraffic-compatible
  connector is installed, ship/AI traffic fetching and display are enabled,
  the vessels are within configured tracking coverage, and SeaTraffic is
  operating normally. Check X-Plane's Log.txt and Plugin Admin.
- **Network reports Connected but no traffic:** quit Little Navmap and Little
  Navconnect fully (File > Quit), leave X-Plane running, restart Little
  Navconnect first and wait for its simulator connection. Then reconnect
  Little Navmap. Verify actual aircraft and vessels.
- **Outdated connector warning:** check the installed version in Plugin
  Admin. Do not overwrite the custom connector with the automatic stock
  installer. Use the compatible SeaTraffic release and retest.
- **Connection or stability failure:** close the applications, restore the
  previously working connector backup and review the log. Do not change
  SeaTraffic's plugin, vessel definitions or Studio workspace to fix a
  connector-version problem.

## Further information

The full adapter, dataref, upstream source and maintenance information is in the [SeaTraffic project connector guide](https://github.com/kartingkid/SeaTraffic-XP12/blob/master/Documentation/LITTLENAVMAP_SETUP.md). The [independent connector release](https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/connector-1.4.5-r1) supplies the binary, corresponding source, licence notices and checksums.
