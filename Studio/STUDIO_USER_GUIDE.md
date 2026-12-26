# SeaTraffic Studio — User guide v3.5

## Current distribution: SeaTraffic v3.5.1 (program v3.5)

Read [SeaTraffic-v3.5-Vessel-Integration-Supplement.pdf](SeaTraffic-v3.5-Vessel-Integration-Supplement.pdf) and [RELEASE_NOTES.md](../RELEASE_NOTES.md). All fourteen vessel types are supported in Route Studio and the XP12 map; use the illustrated key for map symbols. The updated SeaTraffic-LittleXpconnect-v3.5 download enables kinds 1–14 in Little Navmap; its upstream identity is unchanged. The optional XP-Ship-Studio-v3.5-Source.zip is a separate MIT-licensed converter source download requiring Python, Tkinter, NumPy and Pillow. It contains no vessel models or textures. Regions and the previously published sample route/vessel files are unchanged. For an upgrade, back up the plugin and Studio workspace; preserve your routes, vessel catalogue, assignments, settings, lighting and models. Install the new plugin binary AND map_icons/vessel_types.png together. Use the new Studio source and docs; keep your personal workspace. Legacy per-vessel/category map PNGs are no longer used; never remove a referenced model texture. See the new supplement for vessel import/deployment and longer ripple wakes. This Linux runtime requires GLIBC symbol versions up to 2.38; other library dependencies also apply. The public visibility configuration retains 20 km render / 75 km tracking; private preferences and ferry frequencies are not included. The existing Edition 3 manual and earlier supplements remain valid for historical and unchanged features.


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

See the scheduling supplement for supported calendar fields and the v3.4 collision-avoidance supplement for current automatic passing, speed adjustment and berth-occupancy handling. Calendar handling uses simulator day-of-year without a year.

## Fleet smoke and assignment reporting in v3.3

See [Animated Smoke and Fleet Guide](V3.3-SMOKE-AND-FLEET.md) or Help → Animated Smoke and Fleet. Vessels → Vessel Funnel & Smoke Editor opens the configuration editor. Vessels → Vessel assignment report lists explicit route assignments in all saved regions, the current workspace or the visible map area. No explicit assignment does not exclude automatic vessel selection.


**Edition 3 manual:** See SeaTraffic-User-and-Technical-Manual-Edition-3.pdf (also supplied as searchable Studio Help). Clean Studio includes two registered public regions, Worldwide and Great Britain, and the full 18-vessel catalogue. Browse model lists on-disk model files; the catalogue selector lists registered vessels.

## Import and deploy vessels in v3.5

Open the vessel catalogue and choose the intended vessel category before browsing the incoming OBJ8 model. Select the vessel, confirm its display name and dimensions, and complete registration; Studio checks its associated resources and prepares missing individual wakes. Preview the full saved OBJ8 mesh, and confirm that the registered vessel is enabled. Assign the vessel to the selected route in Assignments and save the route configuration. A registered model alone will not create a route or an assignment.

With X-Plane closed, deploy the vessel resources when a new vessel or its resources have changed, and deploy route configuration when a route or assignment has changed. These are separate operations. Check deployment history to confirm both succeeded; close and restart X-Plane. Rename a registered vessel in its catalogue details rather than altering the OBJ filename or catalogue identifier. The illustrated X-Plane map category key is available in Studio Help and the v3.5 supplement.

The optional XP Ship Studio converter is a separate MIT-licensed source distribution. Convert only models you have permission to use; inspect the final OBJ8 and associated textures before importing. No FSX models or textures are supplied with the converter.
