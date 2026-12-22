# SeaTraffic Studio — User guide v3.4

## Current release: SeaTraffic v3.4

**Use the v3.4 plugin and Studio.** Read [SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf](SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf) and [V3.4-RELEASE-NOTES.md](V3.4-RELEASE-NOTES.md) for the current collision avoidance, tracking and diagnostic behaviour. The Edition 3 manual and earlier supplements remain available for unchanged features. The new public package includes 20 km rendering and 75 km tracking. Keep personal settings and configurations when upgrading; do not replace them with the supplied sample data unintentionally. Detailed collision diagnostics is off by default; automatic collision avoidance remains active. LittleXpconnect and Regions downloads retain their previous versions. The following earlier guide text is retained for other installation, operation and reference details; this section supersedes its older version and visibility guidance.


## 1. Initialise your workspace

Install SeaTraffic first. Launch Studio using README.md. Choose File → Import plugin workspace, select the complete plugin folder and review the source and destination. This imports configuration and resources into the local workspace; it does not deploy to X-Plane. Back up existing work before importing a replacement workspace.

## 2. Understand the two regions

The active Studio region controls the route list, map and named Deploy button. XP installed region (on disk) reports the inspected plugin folder, not the live simulator's memory. At startup Studio inspects the standard ~/X-Plane 12/Resources/plugins/SeaTraffic path. After deployment or recovery it inspects that destination. Check the displayed folder, especially for test or nonstandard installations. An unregistered database may be labelled Unknown region. This read-only indicator never imports or overwrites the workspace.

## 3. Manage regions

Use Change region… (File → Regional manager…). Choose Name / register current to register or rename the current workspace. Choose Import saved region to register a compatible regional configuration folder, then select it and choose Open selected region. Switching saves the outgoing region and loads the selected one. Finish drawing and save edits first. Regions share ships.csv and fleet resources; switching does not switch the fleet. Route IDs are scoped to their database identity.

## 4. Find and extend routes

Select a route from the list or map; search by name or ID. Area overview is limited to geographically relevant displayed routes, not the total database. Use Import… for TXT/KMZ/KML additions, not Open to replace the workspace. Use Shipping lanes… for cargo, tanker or cruise routes, or Draw route for manual routes. Build from OpenStreetMap… adds to the active region by default; select Create a new saved region (instead of adding to active region) for a separate collection. Review data attribution and geometry before saving. Online map and OSM services have separate terms and availability limits.

## 5. Edit and simulate

Select a route and choose Edit waypoints. Drag ordinary waypoints or a segment to insert a point. Select a point to delete it; use Move protected point for deliberate endpoint or terminal movement. Undo and Redo support local editing. Original route displays the previous geometry for comparison; OSM / Satellite switches the map. Choose Save locally or Save & simulate. Check terminal references after geometry changes.

Use Terminal to configure a waypoint's dwell time, berth heading, alignment time and forward/starboard offsets. Use Settings for route operating settings and Assignments for vessel selection. Vessels → Vessel catalogue manages the shared fleet; Vessels → Import plugin vessel resources imports compatible resources. Choose vessels appropriate for the route and berth.

Simulate route opens the approximate runtime preview. Choose Vessel, Start at, Playback × (1–60), Loop and Follow. Use Play, Pause, Stop / reset and Step 1s. Check turns, approach, alignment, dwell and departure. This is not collision detection or an exact guarantee of X-Plane behaviour.

## 6. Save and deploy

Save locally, then use File → Validate plugin configuration. Resolve errors. Close X-Plane. Choose the named Deploy button and verify the intended region, route count, destination and currently installed region in the confirmation. Deploy only to the intended plugin folder. Studio backs up managed files and verifies the transaction. The plugin executable is not replaced. Restart X-Plane to load the configuration.

## 7. Recover an installation

File → XP deployment history / Recovery… shows backups and their destinations. Select the appropriate backup and review the confirmation. Recovery affects the selected plugin folder only; the Studio region remains unchanged. The latest matching verified backup is required, and external modifications can block recovery. Older unverified backups are not automatically restorable. Keep operational backups in Studio's backups/ directory. A caught deployment failure is designed to roll back; abrupt power loss is not a tested recovery guarantee.

## 8. Keep your work safe

Back up the Studio source, workspace and regions separately from operational recovery backups. Do not publish personal data or unlicensed artwork. Close Studio before manually copying its working data. Do not run multiple instances against one workspace.

## Scheduling in v3.2

Select a route in Studio, choose Settings and set Operation to scheduled. Assign a suitable vessel using Assignments. Set Number of vessels and Departure interval (minutes). Continuous remains the default for legacy routes.

Enter both First departure and Last departure in UTC HH:MM, or leave both blank for unrestricted daily operation. Enter both seasonal dates in MM-DD format, or leave both blank for year-round operation. Departures are based on simulator UTC, not the computer clock. Existing journeys may finish after the departure window closes. Inactive scheduled vessels may be hidden.

For example, five vessels on a shuttle with a cycle of about 810 minutes and a 180-minute interval can depart at 10:00, 13:00, 16:00 and 19:00 UTC with a 10:00–21:30 departure window. A season of 04-01 to 09-30 restricts new departures. If too few vessels are available, the effective interval increases rather than increasing vessel speed. Check the Studio advisory, save, validate, close X-Plane, deploy and restart.

Day-of-week scheduling is not implemented. Calendar handling uses simulator day-of-year without a year. Scheduled fleets currently use a common model; full berth collision avoidance is not provided.

## Fleet smoke and assignment reporting in v3.3

See [Animated Smoke and Fleet Guide](V3.3-SMOKE-AND-FLEET.md) or Help → Animated Smoke and Fleet. Vessels → Vessel Funnel & Smoke Editor opens the configuration editor. Vessels → Vessel assignment report lists explicit route assignments in all saved regions, the current workspace or the visible map area. No explicit assignment does not exclude automatic vessel selection.


**Edition 3 manual:** See SeaTraffic-User-and-Technical-Manual-Edition-3.pdf (also supplied as searchable Studio Help). Clean Studio includes two registered public regions, Worldwide and Great Britain, and the full 18-vessel catalogue. Browse model lists on-disk model files; the catalogue selector lists registered vessels.
